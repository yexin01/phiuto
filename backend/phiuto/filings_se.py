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
* Wired (2026-10-11), in two halves. The weekly **directory sync** (``python -m phiuto.filings_se``) reads only each
  part's central directory and files ``orgnr → (part, offset, size)`` in a side index beside the register's — a few
  hundred requests and ~100 KB a part, never a report. A run then **looks one company up** by organisation number: one
  range request for its own report, the whitelisted numbers kept in the index so the next run asks nobody. Tenant runs
  never write the directory (spec §5.2); the lookup's cache table is company data, like the directory.

Parsing is stdlib ``zipfile``/``zlib``/``struct`` plus ``lxml`` with entity resolution and network
access switched off — no new dependency.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import logging
import math
import re
import sqlite3
import struct
import sys
import zipfile
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from lxml import etree

from .apiclient import ApiClient, ApiUnavailable
from .htmltext import valid_orgnr

log = logging.getLogger("phiuto.filings_se")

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
_MAX_FIGURE = 1e15       # no company states one this large: a wrong ``scale`` does, and SQLite cannot keep it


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
    if not math.isfinite(value) or abs(value) > _MAX_FIGURE:     # a figure times its scale can still be anything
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


# ── the directory index: orgnr → where its latest report sits ────────────────

DB_NAME = "filings_se.sqlite3"
MAX_PARTS_PER_WEEK = 40          # a week has 2–19 parts; the probe stops at the first 404, this only bounds a host gone wrong
DEFAULT_WEEKS = 60               # a year's reports and a little more: a company files once a year
MAX_AGE_DAYS = 45                # past this the directory is too old to trust for "the latest report"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS parts(url TEXT PRIMARY KEY, part_key TEXT NOT NULL, entries INTEGER NOT NULL, indexed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(orgnr TEXT NOT NULL, fye TEXT NOT NULL, part_url TEXT NOT NULL, part_key TEXT NOT NULL,
    off INTEGER NOT NULL, csize INTEGER NOT NULL, method INTEGER NOT NULL, PRIMARY KEY(orgnr, fye));
CREATE TABLE IF NOT EXISTS facts(orgnr TEXT NOT NULL, fye TEXT NOT NULL, fy_start TEXT NOT NULL, revenue_sek INTEGER,
    employees REAL, read_at TEXT NOT NULL, PRIMARY KEY(orgnr, fye));
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def part_key(year: int, week: int, part: int) -> str:
    """Sortable: a later week's (or a later part's) report supersedes an earlier one for the same fiscal year."""
    return f"{year}-{week:02d}-{part:02d}"


class FilingsIndex:
    """The directory of every digitally filed annual report this host has indexed. Rows are company data — an
    organisation number and where its report is — never a figure and never a person. Opened per call, read-only unless the
    sync is the caller: nothing here holds a connection across an ``await``."""

    def __init__(self, data_dir: Path) -> None:
        self.db_path = data_dir / DB_NAME

    @property
    def synced(self) -> bool:
        return self.db_path.is_file()

    def _connect(self, *, write: bool = False) -> sqlite3.Connection:
        if write:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.db_path)
            con.executescript(_SCHEMA)
            return con
        return sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)

    def age_days(self) -> int | None:
        if not self.synced:
            return None
        try:
            con = self._connect()
            try:
                row = con.execute("SELECT value FROM meta WHERE key='synced_at'").fetchone()
            finally:
                con.close()
            return (date.today() - date.fromisoformat(str(row[0]))).days if row else None
        except (sqlite3.Error, ValueError):
            return None

    def has_part(self, url: str) -> bool:
        con = self._connect(write=True)
        try:
            return con.execute("SELECT 1 FROM parts WHERE url=?", (url,)).fetchone() is not None
        finally:
            con.close()

    def add_part(self, url: str, key: str, entries: list[Entry]) -> int:
        """One part's directory, in one transaction (a part half-written is not a part). A report already known for the
        same company and fiscal year is replaced only by one from a LATER part: a corrected filing wins, whatever order
        the weeks are synced in."""
        con = self._connect(write=True)
        try:
            with con:
                con.executemany(
                    "INSERT INTO entries(orgnr, fye, part_url, part_key, off, csize, method) VALUES(?,?,?,?,?,?,?) "
                    "ON CONFLICT(orgnr, fye) DO UPDATE SET part_url=excluded.part_url, part_key=excluded.part_key, "
                    "off=excluded.off, csize=excluded.csize, method=excluded.method WHERE excluded.part_key > entries.part_key",
                    [(e.orgnr, e.fiscal_year_end, url, key, e.offset, e.compressed_size, e.method) for e in entries])
                con.execute("INSERT OR REPLACE INTO parts(url, part_key, entries, indexed_at) VALUES(?,?,?,?)",
                            (url, key, len(entries), datetime.now(timezone.utc).isoformat(timespec="seconds")))
            return len(entries)
        finally:
            con.close()

    def touch(self) -> None:
        """A sync ran to its end, whether or not it found anything new: the directory is as fresh as today."""
        con = self._connect(write=True)
        try:
            with con:
                con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('synced_at', ?)", (date.today().isoformat(),))
        finally:
            con.close()

    def latest_entry(self, orgnr: str) -> tuple[Entry, str] | None:
        """``(entry, part url)`` of the company's latest fiscal year in the directory, or None."""
        con = self._connect()
        try:
            row = con.execute("SELECT fye, part_url, off, csize, method FROM entries WHERE orgnr=? ORDER BY fye DESC LIMIT 1",
                              (orgnr,)).fetchone()
        finally:
            con.close()
        if row is None:
            return None
        return Entry(orgnr=orgnr, fiscal_year_end=row[0], offset=row[2], compressed_size=row[3], method=row[4]), row[1]

    def cached(self, orgnr: str, fye: str) -> AnnualFacts | None:
        con = self._connect()
        try:
            row = con.execute("SELECT fy_start, revenue_sek, employees FROM facts WHERE orgnr=? AND fye=?", (orgnr, fye)).fetchone()
        finally:
            con.close()
        return None if row is None else AnnualFacts(orgnr=orgnr, fiscal_year_start=row[0], fiscal_year_end=fye,
                                                   revenue_sek=row[1], employees=row[2])

    def remember(self, facts: AnnualFacts) -> None:
        """Keep what a lookup read. The cache is written by the lookup, which the index otherwise only reads: a path the
        DB may not allow (a read-only volume) costs the cache, not the lookup."""
        try:
            con = self._connect(write=True)
            try:
                with con:
                    con.execute("INSERT OR REPLACE INTO facts(orgnr, fye, fy_start, revenue_sek, employees, read_at) "
                                "VALUES(?,?,?,?,?,?)", (facts.orgnr, facts.fiscal_year_end, facts.fiscal_year_start,
                                                        facts.revenue_sek, facts.employees,
                                                        datetime.now(timezone.utc).isoformat(timespec="seconds")))
            finally:
                con.close()
        except sqlite3.Error as exc:
            log.info("annual-report cache not written (%s)", type(exc).__name__)


@dataclass
class IndexReport:
    weeks_probed: int = 0
    parts_added: int = 0
    parts_known: int = 0
    entries_added: int = 0
    failures: int = 0
    stopped: str = ""

    @property
    def complete(self) -> bool:
        """Did the sync read the weeks it was asked for? One in ten may fail: a file broken at its source fails every
        time, and must not keep the whole directory from ever being fresh."""
        return not self.stopped and self.failures * 10 <= self.weeks_probed


def _weeks_back(today: date, weeks: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for k in range(weeks):
        year, week, _ = (today - timedelta(days=7 * k)).isocalendar()
        if (year, week) not in out:
            out.append((year, week))
    return out


async def sync_index(api: ApiClient, index: FilingsIndex, *, weeks: int = DEFAULT_WEEKS, max_requests: int = 4000,
                     today: date | None = None) -> IndexReport:
    """Probe the weekly parts newest first and file the directory of each one not yet in the index. A week's parts are
    numbered from 1 and the first 404 ends the week (a week not published yet answers 404 at part 1). A part that fails
    for any other reason is left for the next sync; a request budget bounds the whole run. Only a sync that read what it
    was asked for (:attr:`IndexReport.complete`) dates the directory: one that was cut short — the process ended, the host
    went away, the budget ran out — would make a company filed in a missing part read as one that has not filed."""
    report = IndexReport()
    for year, week in _weeks_back(today or date.today(), max(1, weeks)):
        report.weeks_probed += 1
        for part in range(1, MAX_PARTS_PER_WEEK + 1):
            if api.calls >= max_requests:
                report.stopped = "request budget"
                return report
            url = part_url(year, week, part)
            if await asyncio.to_thread(index.has_part, url):
                report.parts_known += 1
                continue
            try:
                entries = await index_part(api, url)
            except ApiUnavailable as exc:
                if exc.status != 404:
                    report.failures += 1
                    log.warning("annual-report part %s-%02d/%d not indexed: %s", year, week, part, exc)
                break
            report.entries_added += await asyncio.to_thread(index.add_part, url, part_key(year, week, part), entries)
            report.parts_added += 1
    if report.complete:
        await asyncio.to_thread(index.touch)
    return report


# ── one company, at run time ─────────────────────────────────────────────────


class RunFilings:
    """What one run may ask of the annual-report host (``Sources.filings``): at most ``cap`` reports, three failures in a
    row end it, and a company asked about twice is answered from this run's memory. Never raises — an unavailable source
    is "the figures are not known", the answer a company that does not file digitally gets anyway."""

    name = "Bolagsverket annual reports (digitally filed)"
    licence = "EU high-value dataset — CC BY 4.0"

    def __init__(self, index: FilingsIndex, api: ApiClient, *, cap: int = 40) -> None:
        self.index, self.api, self.cap = index, api, cap
        self.asked = 0
        self._failed_in_a_row = 0
        self._memory: dict[str, AnnualFacts | None] = {}

    @property
    def available(self) -> bool:
        age = self.index.age_days()           # None = never synced to the end, or not readable: not a directory to trust
        return age is not None and age <= MAX_AGE_DAYS and self._failed_in_a_row < 3

    async def aclose(self) -> None:
        await self.api.aclose()

    async def facts_for(self, orgnr: str) -> AnnualFacts | None:
        digits = re.sub(r"\D", "", orgnr or "")
        if digits in self._memory:
            return self._memory[digits]
        if not valid_orgnr(digits) or not self.available:
            return None
        try:
            found = await asyncio.to_thread(self.index.latest_entry, digits)
            cached = await asyncio.to_thread(self.index.cached, digits, found[0].fiscal_year_end) if found else None
        except sqlite3.Error as exc:            # an index that is not the shape this reads: no figures, not a failed run
            log.info("annual-report directory not readable (%s)", type(exc).__name__)
            self._failed_in_a_row += 1
            return None
        if found is None:
            self._memory[digits] = None
            return None
        entry, url = found
        if cached is not None:
            self._memory[digits] = cached
            return cached
        if self.asked >= self.cap:
            return None
        self.asked += 1
        try:
            xhtml = await read_entry(self.api, url, entry)
            facts = await asyncio.to_thread(facts_from_ixbrl, xhtml)
        except ApiUnavailable as exc:           # FilingFormatError is one
            self._failed_in_a_row += 1
            log.info("annual report not read for one company: %s", type(exc).__name__)
            return None
        self._failed_in_a_row = 0
        if facts.orgnr != digits:                # the report must be the company's own; the directory is only a pointer
            self._memory[digits] = None
            return None
        await asyncio.to_thread(self.index.remember, facts)
        self._memory[digits] = facts
        return facts


def report_url(part: str, facts: AnnualFacts) -> str:
    """The address the assessment records as the source of a figure: the weekly part, labelled with the report inside it.
    The label is a fragment, so it is never sent over the wire — the request that read the report went to ``part`` by byte range."""
    return f"{part}#{facts.orgnr}_{facts.fiscal_year_end}"


# ── the weekly sync, by hand: python -m phiuto.filings_se ────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m phiuto.filings_se",
                                     description="Index the weekly Bolagsverket annual-report parts (free; directories only).")
    parser.add_argument("--weeks", type=int, default=DEFAULT_WEEKS, help="how many weeks back to index (default %(default)s)")
    parser.add_argument("--max-requests", type=int, default=4000, help="request budget for this sync (default %(default)s)")
    args = parser.parse_args(argv)
    from .config import get_settings
    from .registers_se import sync_user_agent

    s = get_settings()
    index = FilingsIndex(s.registers_path)
    print(f"Indexing annual-report directories into {index.db_path} (up to {args.weeks} weeks) …", flush=True)

    async def go() -> IndexReport:
        api = ApiClient({BULK_HOST}, user_agent=sync_user_agent(), min_interval_s=0.3, timeout_s=60.0,
                        max_calls=args.max_requests, max_calls_per_host=args.max_requests)
        try:
            return await sync_index(api, index, weeks=args.weeks, max_requests=args.max_requests)
        finally:
            await api.aclose()

    try:
        r = asyncio.run(go())
    except (ApiUnavailable, OSError, sqlite3.Error) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"Done: {r.parts_added} new parts ({r.entries_added:,} reports), {r.parts_known} already known, "
          f"{r.failures} failed{', stopped at the ' + r.stopped if r.stopped else ''}.")
    if not r.complete:
        print("Not complete: the figures are not used until a sync reads every week. Run it again to go on from here.",
              file=sys.stderr)
    return 0 if r.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
