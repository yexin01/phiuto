# ADR-0030 — A table a feature adds is declared once: the schema, the sweep, the export and the erasure read one registry

**Status:** Accepted (2026-12-25) — built and tested; the registry's first entries arrive with the features that own them (ADR-0022 onward).
**Decided:** 2026-12-25
**Review trigger:** the first table that cannot keep to the two rules below (a row about a person, or a row that must leave its workspace). That table does not go in the registry; this record is re-read before it is designed.

## Context

Every workspace is one SQLite file (ADR-0011) and `backend/phiuto/store.py` writes its tables out in one schema string. Each table then needs three more things done by hand, in three other places of the same file: lines in the retention sweep (`Store.sweep`), a key in the owner's download (`Store.export_all`), and a pass in the erasure (`erase_person_report`). Nothing joins the four. `outcomes` — the seller's marks on leads — is in the export and in no sweep, and no test said so; the 2026-12 review found that no test enumerates the workspace's tables at all.

The work that follows this record adds several tables at once, from several modules written in parallel: what the seller marked and why, which companies were already delivered, rules the seller approved, standing scouts, place links, what runs cost and yielded. Each of them would have been one more chance to forget one of the three places, and one more hunk in the same long functions for the next change to collide with.

## Decision

1. **One registry.** `backend/phiuto/tables.py` holds `FEATURE_TABLES`: one `FeatureTable` per table, giving its DDL, the module that owns it, what a row holds, its **retention** (`run`, `result`, `payload`, `days` or `standing`), whether it is **exported**, and what an **erasure** does to it — a hook, or a sentence saying why there is nobody in it to find. Exactly one of the two.
2. **The store reads it.** `Store` creates the registered tables when a workspace opens, deletes their rows in the retention sweep by the declared rule, adds the exported ones to `export_all`, and calls each erasure hook inside its own transaction with a function that takes the erased person's name out of any JSON value. Columns added later are declared on the entry and added in place on open.
3. **An unsound entry stops the workspace from opening.** A missing retention, a missing erasure decision, a name declared twice or a name taken from the store's own tables raises before any table is created. The same check runs in `tests/test_feature_tables.py`, which also exercises each rule against a table registered for the test.
4. **Two rules for every entry.** A row is about a company, a run or the workspace's own work — never about a person: keys are a run id, a registrable domain, a limited company's organisation number or a closed vocabulary; a sole trader's organisation number is passed through `redact.without_personnummer` before it is written. And a row never leaves its workspace: nothing declared here is pooled.
5. **The feature's SQL lives in the feature's module**, through `Store.rows`, `Store.row`, `Store.write` and `Store.tx` — the store's lock-holding helpers under public names, covered by the same run-time guard as every other method of the store.

The store's original tables stay where they are. Moving them would rewrite the erasure code that has the most tests in the repository for no gain.

## Not built

* **A schema version.** Tables are created `IF NOT EXISTS` and columns are added in place, as before. A change that must rewrite existing rows still needs code of its own.
* **Sweeping `outcomes`.** The table predates the registry and the sweep still does not reach it; the marks that replace its role keep their own facts and their own retention (ADR-0024).
* **Cross-workspace statistics.** `identity/14` §10 says what may ever be pooled; nothing in the registry is, and nothing here builds the path.

## Alternatives considered

**Keep adding tables to `store.py` by hand, and add a test that lists them.** The test would catch a table missing from the sweep only if its author also remembered the list — the same act of memory, moved. A declaration that the store executes cannot be half-done.

**Callables for everything (a sweep function and an export function per table).** More freedom than any planned table needs, and a sweep function is exactly where a retention rule gets lost in code. Four named rules cover the cases; a table that fits none of them is the review trigger above.

**One SQLite file per feature.** No shared schema at all — and then the owner's export, the backup, the workspace deletion and the public scout's "remove the directory" all have to learn about every file. One file per workspace is the isolation model; it stays one.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/tables.py`](../../backend/phiuto/tables.py) | The registry, the entry's fields and the soundness check |
| [`../../backend/phiuto/store.py`](../../backend/phiuto/store.py) | Where the registry is read: `__init__`, `_migrate`, `sweep`, `export_all`, `_erase_from_features` |
| [`../../backend/tests/test_feature_tables.py`](../../backend/tests/test_feature_tables.py) | Each rule, against a table registered for the test |
| [`0011-hosted-bring-your-own-key-product.md`](0011-hosted-bring-your-own-key-product.md) | One file per workspace; the owner's right to read and delete everything |
