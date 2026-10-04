"""``filing.fetch`` for Sweden: numeric facts from digitally filed annual reports (``identity/14``
§3; ``docs/adr/0012`` "deferred: annual reports"; spec 2026-09-24 §3.3, S0.8).

Bolagsverket publishes every digitally filed annual report as a free, keyless EU high-value
dataset: weekly ZIP parts of ~105 MB at ``{BULK}/{YYYY}/{WW}_{n}.zip`` (week zero-padded; parts are
found by probing until a 404 — the bucket cannot be listed). Each part holds one entry per report,
``<orgnr>_<fiscal-year-end>.zip``, which is itself a ZIP holding one inline-XBRL ``.xhtml``. All of
this was verified live on 2026-09-24.

What this module does — and, as deliberately, does not:

* It reads a part's **central directory** from the file's last bytes, then fetches **one entry**
  by byte range. A company's report costs its own few kilobytes, never the ~105 MB part.
* It reads a **whitelist of numeric tags only** — net turnover and average employees for the
  fiscal year — plus the report's own organisation number and fiscal-year dates. Every report
  also names its signatories and auditor; those elements are never looked at, so their text never
  leaves this function. Using them would be new personal data under ``identity/08`` E6.
* A missing figure is ``None``, never 0. About half of limited companies file digitally (53 % of AB
  reports in 2024, secondary sources citing Bolagsverket), and in a small verified sample only 3 of
  7 reports tagged average employees at all.
* It is not wired into a run. Ingestion belongs to the register sync as a separate read-only file
  with a stated request budget (spec §5.2), because tenant runs never write the shared index.

Parsing is stdlib ``zipfile``/``zlib``/``struct`` plus ``lxml`` with entity resolution and network
access switched off — no new dependency.
"""

from __future__ import annotations

import io
import math
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass

from lxml import etree

from .apiclient import ApiClient, ApiUnavailable

BULK_HOST = "vardefulla-datamangder.bolagsverket.se"
_BULK = f"https://{BULK_HOST}/arsredovisningar-bulkfiler/arsredovisningar"
TAIL_BYTES = 65_557                  # the end-of-central-directory record plus the longest possible comment
# Sizes seen live on 2026-09-24 [V]: a part of 1,351 entries had a ~96 KB central directory; one
# report entry was ~9 KB; the research round put the median near 13 KB [R]. The caps are headroom.
MAX_CENTRAL_DIRECTORY = 4_000_000
MAX_ENTRY_BYTES = 2_000_000          # one company's zipped report
MAX_XHTML_BYTES = 20_000_000         # one inflated report
_LOCAL_HEADER = 30
_LOCAL_SLACK = 1_024                 # a local header's name + extra field; re-fetched if it is longer

_EOCD, _CENTRAL, _LOCAL = b"PK\x05\x06", b"PK\x01\x02", b"PK\x03\x04"
_ENTRY_NAME = re.compile(r"^(\d{10})_(\d{4}-\d{2}-\d{2})\.zip$")
_IX = "http://www.xbrl.org/2013/inlineXBRL"
_XBRLI = "http://www.xbrl.org/2003/instance"
# local tag name → field. NOTHING outside this map is read.
_NUMERIC = {"Nettoomsattning": "revenue_sek", "MedelantaletAnstallda": "employees"}
_TEXT = {"Organisationsnummer": "orgnr", "RakenskapsarForstaDag": "fiscal_year_start",
         "RakenskapsarSistaDag": "fiscal_year_end"}


class FilingFormatError(ApiUnavailable):
    """The file is not the shape this module reads. Treated like any unavailable source."""


@dataclass(frozen=True)
class Entry:
    orgnr: str                # ten digits
    fiscal_year_end: str      # ISO date, from the entry's own name
    offset: int               # of its local header in the part
    compressed_size: int
    method: int               # 0 stored, 8 deflate


@dataclass(frozen=True)
class AnnualFacts:
    orgnr: str
    fiscal_year_start: str
    fiscal_year_end: str
    revenue_sek: int | None
    employees: float | None   # an average over the year; can be fractional, and is None when not tagged


def part_url(year: int, week: int, part: int) -> str:
    return f"{_BULK}/{year}/{week:02d}_{part}.zip"


# ── the part's table of contents ─────────────────────────────────────────────

def central_directory_location(tail: bytes) -> tuple[int, int]:
    """(offset, size) of the central directory, read from the file's last bytes."""
    at = tail.rfind(_EOCD)
    if at < 0 or len(tail) - at < 22:
        raise FilingFormatError("no end-of-central-directory record in the file's tail")
    _sig, _disk, _cd_disk, _here, _total, size, offset, _comment = struct.unpack("<IHHHHIIH", tail[at:at + 22])
    if offset == 0xFFFFFFFF or size == 0xFFFFFFFF:
        raise FilingFormatError("a ZIP64 part — larger than any part this module was written for")
    return offset, size


def central_directory(cd: bytes) -> list[Entry]:
    entries: list[Entry] = []
    pos = 0
    while pos + 46 <= len(cd) and cd[pos:pos + 4] == _CENTRAL:
        (_sig, _made, _need, _flags, method, _time, _date, _crc, csize, _usize, name_len, extra_len,
         comment_len, _disk, _iattr, _eattr, offset) = struct.unpack("<IHHHHHHIIIHHHHHII", cd[pos:pos + 46])
        name = cd[pos + 46:pos + 46 + name_len].decode("utf-8", "replace")
        match = _ENTRY_NAME.match(name)
        if match:                    # anything else in a part is not a report and is not read
            entries.append(Entry(orgnr=match.group(1), fiscal_year_end=match.group(2), offset=offset,
                                 compressed_size=csize, method=method))
        pos += 46 + name_len + extra_len + comment_len
    return entries


async def index_part(api: ApiClient, url: str) -> list[Entry]:
    """Every report in one weekly part, by organisation number — two small range requests."""
    tail, total = await api.get_bytes(url, suffix=TAIL_BYTES)
    if total is None:
        raise FilingFormatError("the server did not state the file's size")
    offset, size = central_directory_location(tail)
    if size > MAX_CENTRAL_DIRECTORY:
        raise FilingFormatError("central directory larger than any real part")
    tail_start = total - len(tail)
    if offset >= tail_start:
        cd = tail[offset - tail_start: offset - tail_start + size]
    else:
        cd, _ = await api.get_bytes(url, start=offset, end=offset + size - 1, max_bytes=MAX_CENTRAL_DIRECTORY)
    return central_directory(cd)


# ── one company's report ─────────────────────────────────────────────────────

def _inflate(raw: bytes, method: int, limit: int) -> bytes:
    if method == 0:
        data = raw
    elif method == 8:
        engine = zlib.decompressobj(-15)
        try:
            data = engine.decompress(raw, limit + 1)
        except zlib.error as exc:
            raise FilingFormatError("an entry's compressed stream is corrupt") from exc
        if len(data) > limit or engine.unconsumed_tail:
            raise FilingFormatError("an entry inflates past the size limit")
    else:
        raise FilingFormatError(f"compression method {method} is not one this module reads")
    if len(data) > limit:
        raise FilingFormatError("an entry is larger than the size limit")
    return data


async def read_entry(api: ApiClient, url: str, entry: Entry) -> bytes:
    """The report's ``.xhtml``, fetched by byte range and unpacked from its nested ZIP."""
    if entry.compressed_size > MAX_ENTRY_BYTES:
        raise FilingFormatError("a report entry larger than any real one")
    want = _LOCAL_HEADER + _LOCAL_SLACK + entry.compressed_size
    head, _ = await api.get_bytes(url, start=entry.offset, end=entry.offset + want - 1, max_bytes=want)
    if head[:4] != _LOCAL or len(head) < _LOCAL_HEADER:
        raise FilingFormatError("the entry's local header is not where the directory says")
    name_len, extra_len = struct.unpack("<HH", head[26:30])
    start = _LOCAL_HEADER + name_len + extra_len
    raw = head[start:start + entry.compressed_size]
    if len(raw) < entry.compressed_size:            # an unusually long extra field: fetch the rest
        more, _ = await api.get_bytes(url, start=entry.offset + len(head),
                                      end=entry.offset + start + entry.compressed_size - 1, max_bytes=MAX_ENTRY_BYTES)
        raw = (head[start:] + more)[:entry.compressed_size]
    inner = _inflate(raw, entry.method, MAX_ENTRY_BYTES * 4)
    try:
        with zipfile.ZipFile(io.BytesIO(inner)) as z:
            members = [m for m in z.infolist() if m.filename.lower().endswith((".xhtml", ".html", ".xml"))]
            if len(members) != 1:
                raise FilingFormatError(f"expected one report document in the entry, found {len(members)}")
            member = members[0]
            # Only stored or deflate: zipfile bounds a deflate read by the size asked for, but it
            # inflates bzip2 and LZMA members whole before truncating — a forged size would let a few
            # hundred bytes expand to gigabytes in memory. No real report uses either.
            if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise FilingFormatError(f"compression method {member.compress_type} is not one this module reads")
            if member.file_size > MAX_XHTML_BYTES:
                raise FilingFormatError("the report document is larger than the size limit")
            with z.open(member) as f:
                data = f.read(MAX_XHTML_BYTES + 1)
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError, ValueError) as exc:
        # corrupt, encrypted, or an unsupported method: one bad entry is unavailable, not a crash
        raise FilingFormatError("the entry is not a readable ZIP") from exc
    if len(data) > MAX_XHTML_BYTES:
        raise FilingFormatError("the report document inflates past the size limit")
    return data


# ── the facts ────────────────────────────────────────────────────────────────

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, load_dtd=False)


def _local(qname: str) -> str:
    return qname.rsplit(":", 1)[-1]


# Inline-XBRL transformation formats, by local name (Transformation Registries 1-5). A zero-dash
# format says "this dash is a stated 0" — it is tagged, so it is a figure, not a missing one.
_ZERO_DASH = {"fixed-zero", "zerodash", "numdash"}
_COMMA_DECIMAL = {"numcommadecimal", "num-comma-decimal", "numspacecomma", "numdotcomma", "numcomma"}


def _number(el: etree._Element) -> float | None:
    text = "".join(el.itertext()).strip().replace("\u00a0", " ").replace("\u202f", " ")
    fmt = _local((el.get("format") or "").lower())
    if fmt in _ZERO_DASH:
        return 0.0
    if not text or text in {"-", "\u2013", "\u2014"}:
        return None
    if fmt in _COMMA_DECIMAL:        # "1 178 007", "1.178.007,50", "2,5"
        text = text.replace(" ", "").replace(".", "").replace(",", ".")
    else:                            # numdotdecimal, numcommadot, numspacedot, or none: "1,178,007.50", "2.5"
        text = text.replace(" ", "").replace(",", "")
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    scale = el.get("scale") or "0"
    if re.fullmatch(r"-?\d{1,2}", scale):
        value *= 10 ** int(scale)
    if not math.isfinite(value):     # a large figure times its scale can still overflow
        return None
    return -value if el.get("sign") == "-" else value


def _current_contexts(root: etree._Element, start: str, end: str) -> set[str]:
    """The ids of the plain (no dimension) duration contexts for the report's own fiscal year."""
    found: dict[str, tuple[str, str]] = {}
    for ctx in root.iter(f"{{{_XBRLI}}}context"):
        if ctx.find(f".//{{{_XBRLI}}}segment") is not None or ctx.find(f".//{{{_XBRLI}}}scenario") is not None:
            continue
        s = ctx.findtext(f".//{{{_XBRLI}}}startDate") or ""
        e = ctx.findtext(f".//{{{_XBRLI}}}endDate") or ""
        if s and e and ctx.get("id"):
            found[ctx.get("id")] = (s.strip(), e.strip())
    if start and end:
        return {cid for cid, (s, e) in found.items() if (s, e) == (start, end)}
    latest = max((e for _s, e in found.values()), default="")
    return {cid for cid, (_s, e) in found.items() if e == latest}


def facts_from_ixbrl(xhtml: bytes) -> AnnualFacts:
    try:
        root = etree.fromstring(xhtml, _PARSER)
    except etree.XMLSyntaxError as exc:
        raise FilingFormatError("the report is not well-formed XHTML") from exc
    text: dict[str, str] = {}
    for el in root.iter(f"{{{_IX}}}nonNumeric"):
        field = _TEXT.get(_local(el.get("name") or ""))
        if field and field not in text:
            text[field] = "".join(el.itertext()).strip()
    start, end = text.get("fiscal_year_start", ""), text.get("fiscal_year_end", "")
    current = _current_contexts(root, start, end)
    numbers: dict[str, float] = {}
    for el in root.iter(f"{{{_IX}}}nonFraction"):
        field = _NUMERIC.get(_local(el.get("name") or ""))
        if field and field not in numbers and el.get("contextRef") in current:
            value = _number(el)
            if value is not None:
                numbers[field] = value
    orgnr = re.sub(r"\D", "", text.get("orgnr", ""))
    revenue = numbers.get("revenue_sek")
    return AnnualFacts(orgnr=orgnr, fiscal_year_start=start, fiscal_year_end=end,
                       revenue_sek=None if revenue is None else int(round(revenue)),
                       employees=numbers.get("employees"))
