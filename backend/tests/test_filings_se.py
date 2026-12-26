"""Annual-report facts from Bolagsverket's iXBRL bulk, read by byte range (docs/superpowers/specs/
2026-09-24-phiuto-tech-sellers-sweden-design.md §3.3, S0.8). The weekly part, its nested entries and
the report are all synthetic: an invented company, invented signatories, served by a fake that
honours HTTP Range the way the real host does (verified live 2026-09-24)."""

import asyncio
import io
import re
import zipfile

import httpx
import pytest

from phiuto.apiclient import ApiClient, ApiUnavailable
from phiuto.filings_se import (
    BULK_HOST, FilingFormatError, FilingsIndex, MAX_ENTRY_BYTES, facts_from_ixbrl, index_part, part_url, read_entry,
)

SIGNATORIES = ("Sigrid Signatursson", "Revisor Granskningsson")      # invented; must never come out


def report(*, employees: str | None = "12", revenue: str = "1 178") -> bytes:
    emp = (f'<ix:nonFraction name="se-gen-base:MedelantaletAnstallda" contextRef="period0" unitRef="antal" '
           f'decimals="0">{employees}</ix:nonFraction>'
           f'<ix:nonFraction name="se-gen-base:MedelantaletAnstallda" contextRef="period1" unitRef="antal" '
           f'decimals="0">9</ix:nonFraction>') if employees is not None else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:se-gen-base="http://www.taxonomier.se/se/fr/gen-base/2021-10-31"
      xmlns:se-cd-base="http://www.taxonomier.se/se/fr/cd-base/2021-10-31" xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12">
<head><title>Årsredovisning</title></head><body>
<ix:header><ix:resources>
  <xbrli:context id="period0"><xbrli:entity><xbrli:identifier scheme="http://www.bolagsverket.se">4020125797</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="period1"><xbrli:entity><xbrli:identifier scheme="http://www.bolagsverket.se">4020125797</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-01-01</xbrli:startDate><xbrli:endDate>2024-12-31</xbrli:endDate></xbrli:period></xbrli:context>
</ix:resources></ix:header>
<p>Organisationsnummer <ix:nonNumeric name="se-cd-base:Organisationsnummer" contextRef="period0">402012-5797</ix:nonNumeric></p>
<p>Räkenskapsår <ix:nonNumeric name="se-gen-base:RakenskapsarForstaDag" contextRef="period0">2025-01-01</ix:nonNumeric>
 – <ix:nonNumeric name="se-gen-base:RakenskapsarSistaDag" contextRef="period0">2025-12-31</ix:nonNumeric></p>
<p>Nettoomsättning <ix:nonFraction name="se-gen-base:Nettoomsattning" contextRef="period0" unitRef="SEK" scale="3"
  decimals="-3" format="ixt:numspacecomma">{revenue}</ix:nonFraction>
 (föregående år <ix:nonFraction name="se-gen-base:Nettoomsattning" contextRef="period1" unitRef="SEK" scale="3"
  decimals="-3" format="ixt:numspacecomma">1 478</ix:nonFraction>)</p>
<p>Medelantal anställda {emp}</p>
<p>Underskrifter: <ix:nonNumeric name="se-gen-base:UnderskriftHandlingTilltalsnamn" contextRef="period0">Sigrid</ix:nonNumeric>
 <ix:nonNumeric name="se-gen-base:UnderskriftHandlingEfternamn" contextRef="period0">Signatursson</ix:nonNumeric>, verkställande direktör.
 Revisor: <ix:nonNumeric name="se-gen-base:UnderskriftRevisorTilltalsnamn" contextRef="period0">Revisor Granskningsson</ix:nonNumeric></p>
</body></html>""".encode()


def nested(orgnr_fye: str, xhtml: bytes) -> tuple[str, bytes]:
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("8c190196-4a77-4f5e-b99b-925a627bb462.xhtml", xhtml)
    return f"{orgnr_fye}.zip", inner.getvalue()


def weekly_part(entries: list[tuple[str, bytes]]) -> bytes:
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)
    return outer.getvalue()


def serving(blob: bytes, *, honour_range: bool = True, seen: list | None = None) -> ApiClient:
    def handler(request: httpx.Request) -> httpx.Response:
        rng = request.headers.get("range", "")
        if seen is not None:
            seen.append(rng)
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng)
        if not (honour_range and m):
            return httpx.Response(200, content=blob, headers={"content-length": str(len(blob))})
        a, b = m.groups()
        start, end = (len(blob) - int(b), len(blob) - 1) if a == "" else (int(a), min(int(b) if b else len(blob) - 1, len(blob) - 1))
        body = blob[max(start, 0): end + 1]
        return httpx.Response(206, content=body, headers={"content-range": f"bytes {max(start, 0)}-{end}/{len(blob)}"})
    return ApiClient({BULK_HOST}, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(handler))


URL = part_url(2026, 38, 1)


def test_the_part_url_is_zero_padded_like_the_real_host():
    assert URL.endswith("/arsredovisningar/2026/38_1.zip")
    assert part_url(2025, 5, 2).endswith("/2025/05_2.zip")


def test_one_companys_facts_are_read_by_range_without_downloading_the_part():
    part = weekly_part([nested("4020125797_2025-12-31", report()),
                        nested("4020125789_2025-12-31", report(employees=None)),
                        ("README.txt", b"not a report")])
    seen: list[str] = []
    api = serving(part, seen=seen)
    entries = asyncio.run(index_part(api, URL))
    assert [(e.orgnr, e.fiscal_year_end) for e in entries] == [("4020125797", "2025-12-31"),
                                                             ("4020125789", "2025-12-31")]
    facts = facts_from_ixbrl(asyncio.run(read_entry(api, URL, entries[0])))
    assert (facts.orgnr, facts.fiscal_year_start, facts.fiscal_year_end) == ("4020125797", "2025-01-01", "2025-12-31")
    assert facts.revenue_sek == 1_178_000                    # scale 3, the CURRENT year — not 1 478 000
    assert facts.employees == 12.0                           # the current year's average, not last year's 9
    assert all(r.startswith("bytes=") for r in seen)         # every request was a range


def test_signatory_and_auditor_names_are_never_read():
    facts = facts_from_ixbrl(report())
    blob = repr(facts)
    assert not any(part in blob for name in SIGNATORIES for part in name.split())


def test_a_report_that_does_not_tag_employees_says_unknown_not_zero():
    facts = facts_from_ixbrl(report(employees=None))
    assert facts.employees is None and facts.revenue_sek == 1_178_000


def test_a_server_that_ignores_the_range_is_refused_not_downloaded():
    api = serving(weekly_part([nested("4020125797_2025-12-31", report())]), honour_range=False)
    with pytest.raises(ApiUnavailable, match="range was ignored"):
        asyncio.run(index_part(api, URL))


def test_an_oversized_entry_and_a_zip_bomb_are_refused():
    part = weekly_part([nested("4020125797_2025-12-31", report())])
    api = serving(part)
    entry = asyncio.run(index_part(api, URL))[0]
    with pytest.raises(FilingFormatError):
        asyncio.run(read_entry(api, URL, entry.__class__(**{**entry.__dict__, "compressed_size": MAX_ENTRY_BYTES + 1})))
    bomb = weekly_part([nested("4020125797_2025-12-31", b"<html>" + b" " * 30_000_000 + b"</html>")])
    api = serving(bomb)
    with pytest.raises(FilingFormatError):
        asyncio.run(read_entry(api, URL, asyncio.run(index_part(api, URL))[0]))


def test_a_malformed_report_is_a_format_error_not_a_crash():
    with pytest.raises(FilingFormatError):
        facts_from_ixbrl(b"<html><unclosed></html>")


# ── the boundary: one bad entry is unavailable, never a crash (review 2026-09-24) ─────────────

def _patch_inner(inner: bytes, *, flags: int | None = None, method: int | None = None, size: int | None = None) -> bytes:
    """Rewrite the one member's header fields, in its local header AND its central-directory record."""
    import struct
    b = bytearray(inner)
    cd = b.find(b"PK\x01\x02")
    for at, (f_off, m_off, s_off) in ((0, (6, 8, 22)), (cd, (8, 10, 24))):
        if flags is not None:
            struct.pack_into("<H", b, at + f_off, struct.unpack_from("<H", b, at + f_off)[0] | flags)
        if method is not None:
            struct.pack_into("<H", b, at + m_off, method)
        if size is not None:
            struct.pack_into("<I", b, at + s_off, size)
    return bytes(b)


def _inner(xhtml: bytes, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        z.writestr("8c190196-4a77-4f5e-b99b-925a627bb462.xhtml", xhtml)
    return buf.getvalue()


def _read_first(part: bytes):
    api = serving(part)
    return asyncio.run(read_entry(api, URL, asyncio.run(index_part(api, URL))[0]))


@pytest.mark.parametrize("inner,why", [
    pytest.param(_patch_inner(_inner(b"<html/>" * 10), flags=0x1), "not a readable ZIP", id="encrypted"),
    pytest.param(_patch_inner(_inner(b"<html/>" * 10), method=9), "compression method 9", id="deflate64"),
    # a forged small size on a bzip2/LZMA member: zipfile would inflate it whole before truncating, so
    # the refusal must come from the method check, BEFORE any inflation — not from a CRC failure after
    pytest.param(_patch_inner(_inner(b"\0" * 5_000_000, zipfile.ZIP_BZIP2), size=10), "compression method 12",
                 id="bzip2-forged-size"),
    pytest.param(_patch_inner(_inner(b"\0" * 5_000_000, zipfile.ZIP_LZMA), size=10), "compression method 14",
                 id="lzma-forged-size"),
])
def test_an_inner_entry_this_module_does_not_read_is_refused_before_it_is_inflated(inner, why):
    with pytest.raises(FilingFormatError, match=why):
        _read_first(weekly_part([("4020125797_2025-12-31.zip", inner)]))


def test_a_corrupt_stream_at_either_level_is_a_format_error():
    good = _inner(report())
    at = 30 + len("8c190196-4a77-4f5e-b99b-925a627bb462.xhtml") + 20
    corrupt_inner = good[:at] + bytes(x ^ 0xFF for x in good[at:at + 8]) + good[at + 8:]
    with pytest.raises(FilingFormatError):
        _read_first(weekly_part([("4020125797_2025-12-31.zip", corrupt_inner)]))
    part = bytearray(weekly_part([("4020125797_2025-12-31.zip", good)]))
    at = 30 + len("4020125797_2025-12-31.zip") + 10
    part[at:at + 8] = bytes(x ^ 0xFF for x in part[at:at + 8])
    with pytest.raises(FilingFormatError):
        _read_first(bytes(part))


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "1e400", "Infinity"])
def test_a_non_finite_figure_is_no_figure(text):
    assert facts_from_ixbrl(report(revenue=text)).revenue_sek is None


def test_a_figure_a_wrong_scale_blows_up_is_no_figure_and_can_be_kept(tmp_path):
    facts = facts_from_ixbrl(report(revenue="5").replace(b'scale="3"', b'scale="30"', 1))
    assert facts.revenue_sek is None and facts.employees == 12
    FilingsIndex(tmp_path).remember(facts)                # SQLite holds no integer that large: it raised here


def test_the_number_formats_are_read_by_their_exact_names():
    def one(fmt: str, text: str, scale: str = "0"):
        doc = report().replace(
            b'format="ixt:numspacecomma">1 178</ix:nonFraction>',
            f'format="{fmt}">{text}</ix:nonFraction>'.encode()).replace(b'scale="3"\n  decimals="-3" format="' + fmt.encode(),
                                                                     f'scale="{scale}"\n  decimals="-3" format="{fmt}'.encode(), 1)
        return facts_from_ixbrl(doc).revenue_sek
    assert one("ixt:numcommadot", "1,234,500") == 1_234_500          # comma thousands, dot decimal
    assert one("ixt-sec:numdotcomma", "1.234.500") == 1_234_500      # dot thousands, comma decimal
    assert one("ixt:zerodash", "-") == 0                             # a stated zero is a figure, not a gap
    assert one("ixt:fixed-zero", "–") == 0


def test_the_current_year_is_chosen_by_its_context_not_by_where_it_stands_on_the_page():
    swapped = report().replace(b'contextRef="period0" unitRef="SEK"', b'contextRef="__P0__" unitRef="SEK"') \
                      .replace(b'contextRef="period1" unitRef="SEK"', b'contextRef="period0" unitRef="SEK"') \
                      .replace(b'contextRef="__P0__" unitRef="SEK"', b'contextRef="period1" unitRef="SEK"')
    # now the page prints LAST year's figure first; the parser must still take this year's
    assert facts_from_ixbrl(swapped).revenue_sek == 1_478_000        # the value tagged with the current context


def test_a_real_sized_part_is_read_as_its_directory_plus_one_entry_not_downloaded():
    entries = [nested("4020125797_2025-12-31", report())]
    entries += [(f"40{i:08d}_2025-12-31.zip", b"x" * 40) for i in range(1_500)]      # a directory past the tail
    part = weekly_part(entries)
    seen: list[str] = []
    api = serving(part, seen=seen)
    index = asyncio.run(index_part(api, URL))
    assert len(index) == 1_501 and len(seen) == 2                    # the tail, then the directory before it
    facts = facts_from_ixbrl(asyncio.run(read_entry(api, URL, index[0])))
    assert facts.revenue_sek == 1_178_000 and len(seen) == 3
