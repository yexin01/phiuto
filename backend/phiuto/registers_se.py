"""Sweden — the register tier from the free **high-value dataset** bulk file (``docs/adr/0012``).

ADR-0009 and ADR-0010 both said Sweden has no register reachable without a credential. That was
true of the *APIs* and wrong about the *data*: since 3 February 2025 Bolagsverket and Statistics
Sweden (SCB) publish their company base data free of charge, with no agreement and no key, as a
weekly bulk file (EU high-value datasets regulation). SCB's file carries what a universe needs —
every organisation's **SNI 2025 industry codes**, legal form, whether it is actually trading, and
whether it has **opted out of advertising**.

So Sweden is not an HTTP adapter. It is a file synced once a week into a local SQLite index::

    uv run python -m phiuto.registers_se          # ~71 MB download, well under a minute to index

What the index deliberately does **not** hold — decided at ingestion, so it never reaches disk:

* **Sole traders.** Legal form 10 rows are people: the identity number is a *personnummer* and the
  name is a person's name. Only limited companies (legal forms 41/42/43/49) are kept.
* **Anyone who opted out of advertising** (``Reklamsparrtyp`` = 2). A lead list is direct
  marketing; honouring SCB's block is a condition of using its register for that, not a courtesy.
* **Address lines.** ``c/o`` and street fields can name a person. Only the postal town is kept.
* Organisations that are not trading (``FtgStat`` ≠ 1) or no longer in the population (``JEStat`` ≠ 1).

Two limits, stated to the seller rather than hidden: the file has **no head-count and no
website**. Size stays a question for the company's own site, and a website is *resolved* — a
candidate domain is believed only if the page prints this company's organisation number, which
Swedish law requires every limited company's website to do.

Verified against the live file on 2026-09-21: 1,819,996 rows, Windows-1252 (decoding it as UTF-8
silently corrupts 1.5 million names), 657,505 trading limited companies, 4,139 of them opted out.
"""

from __future__ import annotations

import os
import asyncio
import io
import logging
import re
import sqlite3
import sys
import time
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from .apiclient import ApiUnavailable
from .namesafe import LEGAL_FORMS, company_key, fold
from .registers import CompanyRecord, RegisterHit, RegisterPage, RegisterQuery, nace_class, swap_refusal

log = logging.getLogger("phiuto.registers_se")

SCB_BULK_URL = "https://vardefulla-datamangder.bolagsverket.se/scb/scb_bulkfil.zip"
DATASET_PAGE = "https://bolagsverket.se/apierochoppnadata/hamtaforetagsinformation/vardefulladatamangder.5294.html"
_HOST = "vardefulla-datamangder.bolagsverket.se"
_LIMITED_COMPANIES = {"41", "42", "43", "49"}     # bank, insurance, European and other aktiebolag
_OPTED_OUT = "2"                                  # "Företag har frånsagt sig mottagande av reklam"
_MAX_DOWNLOAD = 400_000_000
_MAX_INFLATED = 1_500_000_000     # the real file is ~260 MB uncompressed (2026-09); this is headroom, not a target
DB_NAME = "register_se.sqlite3"
# The file is published weekly and the sync is a weekly job (Q1 item 14): past two weeks a missed sync is said, past
# five an index is refused — the companies registered since, and those struck off, are too many to enumerate as fact.
STALE_AFTER_DAYS = 14
MAX_AGE_DAYS = 35
_LOOKUP_ROWS = 200       # rows one name search reads; a name with this many answers cannot be settled from them

_SCHEMA = """
CREATE TABLE IF NOT EXISTS company (orgnr TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL DEFAULT '',
                                    registered TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS sni (code TEXT NOT NULL, orgnr TEXT NOT NULL, rank INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sni_code ON sni(code, rank);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass
class SyncReport:
    rows_read: int = 0
    kept: int = 0
    people_skipped: int = 0          # sole traders: never written
    opted_out_skipped: int = 0       # advertising block: never written
    seconds: float = 0.0
    source_file: str = ""


def _format_orgnr(pe_org_nr: str) -> str:
    """``165560343161`` → ``556034-3161``. A legal person's PeOrgNr is ``16`` + the 10-digit number;
    anything else (``19…``/``20…`` is a personnummer) is refused by returning ``''``."""
    if len(pe_org_nr) == 12 and pe_org_nr.startswith("16") and pe_org_nr.isdigit():
        return f"{pe_org_nr[2:8]}-{pe_org_nr[8:]}"
    return ""


def build_index(zip_path: Path, db_path: Path) -> SyncReport:
    """Stream the bulk file into a fresh index, then swap it in — a failed sync, or one that would lose most of what the
    index holds (:func:`registers.swap_refusal`), leaves the old index untouched and dated as it was. The filters in this
    function are the personal-data boundary; see the module docstring before loosening any of them."""
    started = time.monotonic()
    report = SyncReport()
    tmp = db_path.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(_SCHEMA)
        with zipfile.ZipFile(zip_path) as archive:
            member = next((n for n in archive.namelist() if n.lower().endswith(".txt")), "")
            if not member:
                raise ApiUnavailable("the SCB bulk archive holds no .txt member — its layout changed")
            # The download cap bounds the ZIP; this bounds what comes OUT of it. The data directory is
            # shared with the application in a hosted deployment, so an archive that inflates without
            # end must fail here, not when the volume is full. The declared size is checked first
            # and then not trusted: the stream is counted as it is read.
            if archive.getinfo(member).file_size > _MAX_INFLATED:
                raise ApiUnavailable(f"the SCB bulk file declares {archive.getinfo(member).file_size:,} bytes "
                                     f"uncompressed — more than the {_MAX_INFLATED:,} this sync will read")
            report.source_file = member
            with archive.open(member) as inflated:
                raw = _Capped(inflated, _MAX_INFLATED)
                text = io.TextIOWrapper(raw, encoding="cp1252", errors="replace", newline="")
                columns = {name: i for i, name in enumerate(text.readline().rstrip("\r\n").split("\t"))}
                need = ("PeOrgNr", "Namn", "JurForm", "FtgStat", "JEStat", "Reklamsparrtyp", "PostOrt", "RegDatKtid", "Ng1")
                missing = [c for c in need if c not in columns]
                if missing:
                    raise ApiUnavailable(f"the SCB bulk file no longer has the columns {missing} — its layout changed")
                ix = {c: columns[c] for c in need}
                ng = [columns[f"Ng{i}"] for i in range(1, 6) if f"Ng{i}" in columns]
                companies: list[tuple[str, str, str, str]] = []
                codes: list[tuple[str, str, int]] = []
                for line in text:
                    p = line.rstrip("\r\n").split("\t")
                    if len(p) <= max(columns.values()) - 1:
                        continue
                    report.rows_read += 1
                    if p[ix["JurForm"]] not in _LIMITED_COMPANIES:
                        report.people_skipped += p[ix["JurForm"]] == "10"
                        continue
                    orgnr = _format_orgnr(p[ix["PeOrgNr"]])
                    if not orgnr or p[ix["FtgStat"]] != "1" or p[ix["JEStat"]] != "1":
                        continue
                    if p[ix["Reklamsparrtyp"]] == _OPTED_OUT:
                        report.opted_out_skipped += 1
                        continue
                    companies.append((orgnr, p[ix["Namn"]].strip(), p[ix["PostOrt"]].strip().title(), p[ix["RegDatKtid"]].strip()))
                    codes += [(p[i].strip(), orgnr, rank) for rank, i in enumerate(ng, 1) if p[i].strip().isdigit()]
                    if len(companies) >= 20_000:
                        con.executemany("INSERT OR REPLACE INTO company VALUES (?,?,?,?)", companies)
                        con.executemany("INSERT INTO sni VALUES (?,?,?)", codes)
                        report.kept += len(companies)
                        companies, codes = [], []
                con.executemany("INSERT OR REPLACE INTO company VALUES (?,?,?,?)", companies)
                con.executemany("INSERT INTO sni VALUES (?,?,?)", codes)
                report.kept += len(companies)
        # counted by the companies that have a class, which are the only ones a run can be served
        if why := swap_refusal(con, db_path, "SELECT COUNT(DISTINCT orgnr) FROM sni"):
            raise ApiUnavailable(f"the SCB bulk file was refused: {why}")
        con.execute("INSERT OR REPLACE INTO meta VALUES ('source_file', ?)", (report.source_file,))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('synced_at', ?)", (time.strftime("%Y-%m-%d"),))
        con.commit()
    except BaseException:
        con.close()
        tmp.unlink(missing_ok=True)       # a failed build leaves nothing behind — not even half an index
        raise
    con.close()
    tmp.replace(db_path)
    report.seconds = round(time.monotonic() - started, 1)
    return report


class _Capped(io.RawIOBase):
    """A read-only view of a stream that refuses to yield more than ``limit`` bytes."""

    def __init__(self, inner: io.BufferedIOBase, limit: int) -> None:
        self._inner, self._left = inner, limit

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:  # type: ignore[no-untyped-def]
        chunk = self._inner.read(len(buffer))
        self._left -= len(chunk)
        if self._left < 0:
            raise ApiUnavailable("the SCB bulk file inflated past the size this sync will read — refused")
        buffer[: len(chunk)] = chunk
        return len(chunk)


def download(zip_path: Path, *, user_agent: str, transport: httpx.BaseTransport | None = None) -> None:
    """One fixed URL on one fixed host; redirects are not followed and the size is capped.

    ``trust_env=False`` because httpx otherwise reads HTTPS_PROXY/HTTP_PROXY/ALL_PROXY from the process:
    a leftover in a hosted deployment would route even this download through an endpoint the operator
    chose. ``hosting.load_hosting`` refuses those variables, but a list of names is never provably
    complete, and a fixed host is only fixed if nothing re-points the connection underneath it."""
    with httpx.Client(transport=transport, follow_redirects=False, trust_env=False,
                      timeout=httpx.Timeout(120.0, connect=10.0),
                      headers={"User-Agent": user_agent}) as client:
        with client.stream("GET", SCB_BULK_URL) as resp:
            if resp.url.host != _HOST or resp.status_code != 200:
                raise ApiUnavailable(f"{_HOST}: HTTP {resp.status_code}", status=resp.status_code)
            size = 0
            # the raw file holds every sole trader in Sweden with their identity number: readable by its owner only, from
            # the first byte (the process umask would make it group- or world-readable), and a leftover of a killed
            # process is removed by the next sync before anything is written (security plan data-04)
            zip_path.unlink(missing_ok=True)
            fd = os.open(zip_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                for chunk in resp.iter_bytes(1 << 20):
                    size += len(chunk)
                    if size > _MAX_DOWNLOAD:
                        raise ApiUnavailable(f"{_HOST}: the bulk file is larger than {_MAX_DOWNLOAD} bytes")
                    out.write(chunk)


def sync(data_dir: Path, *, user_agent: str) -> SyncReport:
    data_dir.mkdir(parents=True, exist_ok=True)
    zip_path = data_dir / "scb_bulkfil.zip"
    try:
        download(zip_path, user_agent=user_agent)
        return build_index(zip_path, data_dir / DB_NAME)
    finally:
        zip_path.unlink(missing_ok=True)      # the raw file holds every sole trader in Sweden: never keep it


class SwedenRegister:
    """``register.enumerate`` for Sweden, over the local index. Rows whose organisation number is
    in :attr:`prefer` — employers with a live job ad for the seller's buyer, from the open job-ads
    API — come first; after them, the longest-established companies. With no head-count in the
    file, that ordering is what keeps a wave from being spent on dormant shells."""

    code, name = "scb_se", "Statistics Sweden / Bolagsverket (high-value dataset)"
    licence = "EU high-value dataset — free reuse; advertising opt-outs honoured"
    countries = frozenset({"SE"})
    filters_size = False

    def __init__(self, data_dir: Path) -> None:
        self.db_path = data_dir / DB_NAME
        self.prefer: set[str] = set()

    @property
    def synced(self) -> bool:
        return self.db_path.is_file()

    def age_days(self) -> int | None:
        """Days since the index was built, from the date its own sync wrote (``meta.synced_at``) — None when there is
        no index, or it carries no readable date."""
        if not self.synced:
            return None
        try:
            con = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
            try:
                row = con.execute("SELECT value FROM meta WHERE key='synced_at'").fetchone()
            finally:
                con.close()
            return (date.today() - date.fromisoformat(str(row[0]))).days if row else None
        except (sqlite3.Error, ValueError):
            return None

    def _connect(self) -> sqlite3.Connection:
        if not self.synced:
            raise ApiUnavailable("the Swedish register is not synced on this server — run "
                                 "`uv run python -m phiuto.registers_se` (free, ~71 MB, weekly)")
        age = self.age_days()
        if age is not None and age > MAX_AGE_DAYS:
            raise ApiUnavailable(f"the Swedish register index is {age} days old, older than {MAX_AGE_DAYS} — sync it "
                                 "with `uv run python -m phiuto.registers_se` (weekly)")
        return sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)

    @staticmethod
    def _within(q: RegisterQuery) -> tuple[str, list[str]]:
        """The postal towns ``q`` is narrowed to, as a condition on ``sni.orgnr`` — nothing when it names none."""
        if not q.areas:
            return "", []
        marks = ",".join("?" * len(q.areas))
        return f" AND orgnr IN (SELECT orgnr FROM company WHERE city IN ({marks}))", list(q.areas)

    @staticmethod
    def _where(q: RegisterQuery) -> tuple[str, list[str]]:
        # A range, not LIKE: SQLite's default case-insensitive LIKE cannot use the BINARY index on
        # sni.code, so every lookup scanned the table. Codes are digits only, and ":" sorts right after
        # "9", so [class, class + ":") holds exactly the codes that start with the class.
        classes = [c for c in dict.fromkeys(nace_class(c) for c in q.industry_codes) if c]
        return (" OR ".join("(code >= ? AND code < ?)" for _ in classes),
                [bound for c in classes for bound in (c, c + ":")])

    # The queries run in a worker thread: SQLite is synchronous, an industry class can hold tens of
    # thousands of rows, and the event loop is shared by every company in flight (and, hosted,
    # every workspace). Ordering and paging happen in SQL, so a page costs its own rows, not all.

    def _count_sync(self, q: RegisterQuery) -> int:
        where, args = self._where(q)
        if not where:
            return 0
        within, towns = self._within(q)
        try:
            with self._connect() as con:
                return int(con.execute(f"SELECT COUNT(DISTINCT orgnr) FROM sni WHERE ({where}){within}",
                                       [*args, *towns]).fetchone()[0])
        except sqlite3.Error as exc:
            raise ApiUnavailable(f"Swedish register index: {type(exc).__name__}") from exc

    def _enumerate_sync(self, q: RegisterQuery) -> RegisterPage:
        where, args = self._where(q)
        if not where:
            return RegisterPage([], 0)
        within, towns = self._within(q)
        try:
            with self._connect() as con:
                # the "hiring now" set goes into a TEMP table (allowed on a read-only connection) so
                # the ordering — hiring → main activity before secondary → longest established → a
                # stable tiebreak — is one SQL ORDER BY with LIMIT/OFFSET, not a sort of every row
                con.execute("CREATE TEMP TABLE prefer (orgnr TEXT PRIMARY KEY)")
                con.executemany("INSERT OR IGNORE INTO prefer VALUES (?)", [(o,) for o in self.prefer])
                total = int(con.execute(f"SELECT COUNT(DISTINCT orgnr) FROM sni WHERE ({where}){within}",
                                        [*args, *towns]).fetchone()[0])
                # filtered in SQL, so a page is a page of the area: nothing outside it is ever looked up
                area = f" AND c.city IN ({','.join('?' * len(towns))})" if towns else ""
                rows = con.execute(
                    f"SELECT c.orgnr, c.name, c.city, (p.orgnr IS NOT NULL) FROM sni s JOIN company c USING (orgnr) "
                    f"LEFT JOIN prefer p ON p.orgnr = c.orgnr WHERE ({where}){area} GROUP BY c.orgnr "
                    "ORDER BY (p.orgnr IS NULL), MIN(s.rank), COALESCE(NULLIF(c.registered, ''), '9'), c.orgnr "
                    "LIMIT ? OFFSET ?", [*args, *towns, q.limit, q.page * q.limit]).fetchall()
                synced = (con.execute("SELECT value FROM meta WHERE key='synced_at'").fetchone() or [""])[0]
        except sqlite3.Error as exc:
            raise ApiUnavailable(f"Swedish register index: {type(exc).__name__}") from exc
        hits = [RegisterHit(name=name, orgnr=orgnr, city=city, country="SE", register=self.name, licence=self.licence,
                            note=("Hiring for your buyer's role right now; " if hiring else "")
                                 + f"SNI 2025 class match (file of {synced})",
                            source_url=DATASET_PAGE) for orgnr, name, city, hiring in rows]
        return RegisterPage(hits, total)

    def _lookup_sync(self, name: str) -> tuple[list[CompanyRecord], bool]:
        key = company_key(name)
        # the words as written (a folded one would not match "Häggström"), a legal form apart: the file writes it on
        # either side of the name, or not at all
        words = [w for w in re.findall(r"[^\W_]+", name) if len(w) >= 3 and fold(w) not in LEGAL_FORMS | {"publ"}][:4]
        if not key or not words:
            return [], True
        try:
            with self._connect() as con:
                rows = con.execute(f"SELECT orgnr, name, city FROM company WHERE {' AND '.join(['name LIKE ?'] * len(words))} "
                                   "LIMIT ?", [*(f"%{w}%" for w in words), _LOOKUP_ROWS]).fetchall()
                found = [(orgnr, registered, city) for orgnr, registered, city in rows if company_key(registered) == key]
                marks = ",".join("?" * len(found))
                codes = dict(con.execute(f"SELECT orgnr, code FROM sni WHERE rank = 1 AND orgnr IN ({marks})",
                                         [orgnr for orgnr, _n, _c in found]).fetchall()) if found else {}
        except sqlite3.Error as exc:
            raise ApiUnavailable(f"Swedish register index: {type(exc).__name__}") from exc
        return ([CompanyRecord(name=registered, orgnr=orgnr, country="SE", code=nace_class(codes.get(orgnr, "")),
                               city=city) for orgnr, registered, city in found], len(rows) < _LOOKUP_ROWS)

    async def lookup(self, name: str) -> tuple[list[CompanyRecord], bool]:
        """``(the limited companies in the index under this name, whether that is every one of them)``. Local: no
        request leaves the server."""
        return await asyncio.to_thread(self._lookup_sync, name)

    async def count(self, q: RegisterQuery) -> int | None:
        return await asyncio.to_thread(self._count_sync, q)

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        return await asyncio.to_thread(self._enumerate_sync, q)


def sync_user_agent() -> str:
    """What the sync job says it is: on an internet-facing deployment (hosted or public), exactly what a run of
    that server tells the open-data APIs (``tenancy.run_settings``) — the product's name, and in public mode the
    contact the boot gates checked (audit boot-04). The ``Settings`` default names a local demo, and the
    register's operator should not see that from a production host.

    The sync runs as its own sidecar beside the server and shares its settings file, not the keys the compose
    file sets for the app alone (``PHIUTO_PUBLIC_URL``, ``FORWARDED_ALLOW_IPS``), so ``load_hosting`` may refuse
    here. A name for a ``User-Agent`` header is not worth failing every sync over: a hosted refusal degrades to
    the ``Settings`` string, honest if less specific; a public one still sends the product's name with only a
    contact the boot gate would accept — never ``PHIUTO_USER_AGENT`` or ``PHIUTO_CONTACT``, which nothing checked
    (B1d review I-1)."""
    from .config import get_settings, load_env
    from .hosting import Hosting, HostingConfigError, checked_contact, load_hosting
    from .tenancy import run_settings

    s = get_settings()
    try:
        h = load_hosting()
    except HostingConfigError:
        env = load_env()
        if env.get("PHIUTO_MODE", "").strip().lower() != "public":
            return s.open_data_user_agent
        h = Hosting(mode="public", contact_url=checked_contact(env))    # only the mode and contact reach the string
    return (run_settings(s, h, s.data_dir) if h.internet_facing else s).open_data_user_agent


def main() -> int:
    from .config import get_settings
    s = get_settings()
    print(f"Syncing the Swedish register into {s.registers_path / DB_NAME} …", flush=True)
    try:
        r = sync(s.registers_path, user_agent=sync_user_agent())
    except (ApiUnavailable, httpx.HTTPError, OSError, zipfile.BadZipFile) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"Done in {r.seconds}s from {r.source_file}: {r.kept:,} trading limited companies indexed; "
          f"{r.people_skipped:,} sole traders and {r.opted_out_skipped:,} advertising opt-outs never written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
