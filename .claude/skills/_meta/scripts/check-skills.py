#!/usr/bin/env python3
"""Static check over .claude/skills/ — frontmatter contract + reference integrity.

Enforces the conventions _meta/SKILL.md documents, which nothing else enforces:
frontmatter is exactly `name` + `description`, `name` equals the directory name,
and no skill points at a file, path or sibling skill that does not exist here.

    python3 .claude/skills/_meta/scripts/check-skills.py

Stdlib only, no network, no model call. Exit 0 = clean, 1 = at least one error.
Warnings are advisory and never fail the run.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]          # …/<repo>
SKILLS = ROOT / ".claude" / "skills"
ROOT_ENTRIES = {p.name for p in ROOT.iterdir()}

ALLOWED_KEYS = {"name", "description"}
DESC_MAX = 1000  # bytes — every description is loaded into every session

# Path prefixes belonging to the repo this harness was imported from.
IMPORTED = ("backend/", "supabase/", "src/", "alembic/", "_dev-notes/",
            "docs/CODEMAPS/", "docs/adr/", "docs/agents/", "CONTEXT.md")
# Exists on disk, but is a withdrawn stub — never cite it.
WITHDRAWN = ("docs/backend/IMPLEMENTATION-PLAN.md",)
# Deleted skills. Naming one is always a stale reference. Bare English words
# ("security", "gdpr") are deliberately not listed — too many false positives.
DELETED = {
    "scopes-app-patterns", "eng-i18n-parity", "eng-clerk-role-guard",
    "feature-payments", "feature-settings", "feature-superadmin",
    "feature-workflows", "pipeline-migration-gate",
    "pipeline-cloud-tasks", "pipeline-ship-check", "eng-backend-endpoint",
    "eng-frontend-component", "eng-llm-agents", "eng-agent-builder",
    "eng-agent-design-principles", "eng-debugging-triage",
    "skill-quality-reviewer", "scopes-reviewer", "scopes-tenancy-auditor",
    "scopes-prompt-auditor", "scopes-data-engineer", "scopes-test-author",
}
# Prefixes that only ever start a local skill name here, so an unknown one is drift.
SKILLISH = re.compile(r"\b((?:pipeline|eng)-[a-z0-9]+(?:-[a-z0-9]+)*)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
TICKED = re.compile(r"`([^`\n]+)`")
KEY = re.compile(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$")


def frontmatter(text):
    """-> (dict of top-level key -> raw value, list of errors)."""
    if not text.startswith("---\n"):
        return {}, ["no '---' frontmatter block at the top of the file"]
    end = text.find("\n---", 3)
    if end == -1:
        return {}, ["frontmatter block is never closed"]
    keys, errs, last = {}, [], None
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        m = KEY.match(line)
        if m:
            last = m.group(1)
            keys[last] = m.group(2).strip()
        elif line[:1] in (" ", "\t") and last:
            keys[last] += " " + line.strip()
        else:
            errs.append("frontmatter line is not a top-level key: %r" % line[:60])
    return keys, errs


def check_ref(token, base, strict, errs, warns, vocab=True):
    """Validate one path-shaped token. Links are errors; loose prose is a warning."""
    t = token.strip().rstrip(".,;:")
    if not t or " " in t or "://" in t or "<" in t or ">" in t or t.startswith(("#", "mailto:")):
        return
    t = t.split("#", 1)[0]
    for bad in WITHDRAWN if vocab else ():
        if t.startswith(bad):
            errs.append("cites %s — a withdrawn stub; never reference it" % bad)
            return
    for bad in IMPORTED if vocab else ():
        if t.startswith(bad):
            errs.append("references `%s` — `%s` is not a path in this repo" % (t, bad))
            return
    if "/" not in t:
        return
    star = t.find("*")
    probe = (t[:star] if star != -1 else t).rstrip("/")
    if star != -1:                       # a glob: the directory it globs must exist
        probe = probe.rsplit("/", 1)[0] if "/" in probe else probe
    if not probe:
        return
    if probe.split("/")[0] in ROOT_ENTRIES:
        target = ROOT / probe
    elif strict:
        target = base / probe
    else:
        return
    if not target.exists():
        (errs if strict else warns).append("points at `%s` — no such file or directory" % t)


def check_skill(name, skill_dir, known):
    # _meta is where the forbidden vocabulary is written down, so it is exempt from the
    # vocabulary checks (and only those). Everything structural still applies to it.
    vocab = name != "_meta"
    errs, warns = [], []
    md = skill_dir / "SKILL.md"
    if not md.exists():
        return ["no SKILL.md"], [], 0

    keys, ferrs = frontmatter(md.read_text(encoding="utf-8"))
    errs += ferrs
    extra = sorted(set(keys) - ALLOWED_KEYS)
    if extra:
        errs.append("frontmatter has keys beyond name + description: %s" % ", ".join(extra))
    for missing in sorted(ALLOWED_KEYS - set(keys)):
        errs.append("frontmatter is missing `%s:`" % missing)

    declared = keys.get("name", "").strip("'\"")
    if declared and declared != name:
        errs.append("frontmatter name `%s` != directory name `%s`" % (declared, name))

    desc = keys.get("description", "")
    if desc and desc[:1] not in ("'", '"', "|", ">") and (": " in desc or desc.endswith(":")):
        warns.append("description is an unquoted YAML scalar containing ': ' — quote it")
    size = len(desc.encode("utf-8"))
    if size > DESC_MAX:
        warns.append("description is %d bytes (soft budget %d) — you pay this every "
                     "session, invoked or not" % (size, DESC_MAX))

    for f in sorted(skill_dir.rglob("*.md")):
        text = f.read_text(encoding="utf-8")
        where = f.relative_to(skill_dir)
        e, w = [], []
        for m in LINK.finditer(text):
            check_ref(m.group(1), f.parent, True, e, w, vocab)
        for m in TICKED.finditer(text):
            check_ref(m.group(1), f.parent, False, e, w, vocab)
        refs = set(SKILLISH.findall(text))
        if vocab:
            refs |= set(DELETED) & set(re.findall(r"[a-z][a-z0-9-]+", text))
        for ref in refs:
            if vocab and ref in DELETED:
                e.append("names `%s`, a deleted skill" % ref)
            elif ref not in known:
                e.append("names skill `%s`, which does not exist" % ref)
        errs += ["%s: %s" % (where, x) for x in dict.fromkeys(e)]
        warns += ["%s: %s" % (where, x) for x in dict.fromkeys(w)]

    deep = [p for p in skill_dir.rglob("*.md") if len(p.relative_to(skill_dir).parts) > 2]
    if deep:
        warns.append("nested more than one level deep: %s"
                     % ", ".join(str(p.relative_to(skill_dir)) for p in deep))
    return errs, warns, size


def main():
    dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir() and not p.name.startswith("."))
    known = {p.name for p in dirs}
    if not dirs:
        print("no skills found under %s" % SKILLS, file=sys.stderr)
        return 1

    failed = total = 0
    for d in dirs:
        errs, warns, size = check_skill(d.name, d, known)
        total += size
        if errs:
            failed += 1
        print("%s  %s" % ("FAIL" if errs else ("warn" if warns else "ok  "), d.name))
        for x in errs:
            print("      error: %s" % x)
        for x in warns:
            print("      warn:  %s" % x)

    print("\n%d skills · %d bytes of always-loaded description" % (len(dirs), total))
    print("clean" if not failed else "FAIL — %d skill(s) with errors" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
