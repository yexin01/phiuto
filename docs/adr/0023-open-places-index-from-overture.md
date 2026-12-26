# ADR-0023 — An open places index (Overture Maps) is imported by the operator and read locally

**Status:** Accepted (2026-12-25) — built and tested on hand-made files; **neither the export query nor the import has ever run against real Overture data**, so sizes, yields and the values real rows hold are unknown.
**Decided:** 2026-12-25
> **Update 2026-12-25:** discovery now calls `websites_for` (point 7; first bullet of "Not built"): for a register row with no website on file, the sites the index states are tried before the guessed domains and before any search, each under the same confirmation as a guess.
**Review trigger:** the first real import. Before it is relied on: run the documented query as written, check the report's counts (how much the confidence threshold, the missing websites and the personal filter leave out), look at what `region`, `datasets` and `licences` really hold, and read a sample of the rows for people's own businesses. Also: a change of Overture's `places` schema, taxonomy or per-source licences; a legal review (`identity/08` E6) reaching this source.

> **Update 2026-12-25:** the pipeline does pass an area to this index, unlike what *Not built* says below. For a goal that
> names a Swedish county or town, and not Sweden as a whole, discovery narrows each Swedish query to the postal towns it
> knows for that area (`geo.swedish_areas`). Why: the list was made for the company register, which is filed by postal
> town, and `Discovery._query` hands the same list to every source. This adapter then keeps only places whose locality is
> one of those towns. **Left out:** places whose locality is blank, or is a village or district that is not on the list,
> even where their region code puts them in the county. The region code does not help, because the list holds town names
> and the adapter reads it only for an area written as a code.

> **Update 2026-12-26:** an import that would hold fewer than half the places the index holds is refused as well (a file
> cut in the middle reads without an error); delete the index to force it.

## Context

The company registers list limited companies by industry class, and only some hold a website. Wikidata lists the well known. OpenStreetMap (`places_osm.py`) reaches local businesses, through a public service whose usage policy is not written for commercial bulk use, and only as far as volunteers have mapped. The obvious other source, Google's Places API, is paid and its terms restrict keeping what it returns, so it cannot feed a stored lead list.

Overture Maps Foundation publishes a `places` theme as open data: name, taxonomy, address, websites, an existence confidence and the sources of each record, under CDLA-Permissive-2.0, with Apache-2.0 (Foursquare) and CC0-1.0 (AllThePlaces) for some sources. It carries no OpenStreetMap data. It is published as GeoParquet files on object storage, with a release each month.

## Decision

1. **The operator imports, the engine reads.** The operator exports a CSV from the GeoParquet with a tool of their own (the DuckDB query is in `places_overture.py` and `backend/README.md`) and runs `python -m phiuto.places_overture import`. That builds one SQLite index in the shared register directory, like the Swedish register: company data, not workspace data, so it is not in the feature-table registry of ADR-0030. No request leaves at run time and nothing new is installed.
2. **Off unless switched on and present.** `PHIUTO_OVERTURE_PLACES=1` and an index file, or the adapter is not there.
3. **The personal-data boundary is at ingestion.** The import reads a named set of columns and nothing else: no e-mail address, phone number, social link, street address or coordinate is stored, whatever the file carries. It drops places that read as one person's (`namesafe.looks_personal` on the name and on the site's own label) or whose name carries a way to reach someone, places marked closed, those under a confidence of 0.7 (configurable) or with none, and those with no website of their own (a social page or a directory entry is not one). A website's query and fragment are dropped, as is a path that names a person.
4. **A lead list, not a register.** `official = False`: rows are filed as directory leads with no registration number and no register name, verified on the company's own site like any other. In the professions and trades where sole traders dominate, a sector search returns only names with a legal form — the rule the OpenStreetMap adapter keeps.
5. **Attribution travels with the row.** Each lead's note carries the licence, any other licence its record is under, and the datasets it was made of; its link is Overture's attribution and licensing page, since there is no public page per place.
6. **The same words mean the same sectors.** A plan's industry terms are matched by the OpenStreetMap adapter's table (`places_osm.SECTORS`), and each sector has a list of Overture taxonomy categories (release 2026-10-21.0). Where no term names a sector, NACE classes do; a term that names none is also looked for in business names. No model call.
7. **A website candidate for another source's company.** `websites_for(name, town, country)` returns sites of places with the same name (legal forms aside), town and country. A candidate is not an answer: it must pass the same confirmation as a guessed domain.

The same change makes the OpenStreetMap adapter's Overpass address configurable (`PHIUTO_OVERPASS_URL`, only that host contacted, the public instance unchanged as the default), so a commercial deployment can run or rent its own.

## Not built

* **The call to `websites_for`.** The method is built and tested; `Discovery._resolve_website` does not ask it yet.
* **An area from the goal.** The adapter narrows by town or region code (`areas`), but a register query carries no area, so the pipeline passes none and searches the whole country.
* **Refreshing.** No job downloads or re-imports; `doctor` shows the build date and the operator re-runs the import. An import replaces the whole index.
* **A refusal in hosted or public mode.** Nothing is sent anywhere, so switching it on is the operator's decision in every mode. The legitimate-interest drafts in `docs/legal/` do not mention this source.
* **The Apache-2.0 notice file in exports.** The licence and source names travel on each lead; whether an export handed to a client must carry Foursquare's NOTICE is a question for the legal review.

## Alternatives considered

**Overture's vector tiles (PMTiles), read with HTTP range requests.** No export step, but a tile decoder of our own, a network read during runs, tiles chosen by map area when a plan names a country and a sector, and a product Overture builds for inspecting the data, not as a data interface.

**Reading the GeoParquet directly.** Needs a Parquet reader and its compression codecs: a new dependency, which the project does not take.

**A hosted query service** (a cloud warehouse's mirror, or a third party's API). An account, a key and a bill per question, and a new recipient of what a plan is looking for.

**Google Places.** Its terms do not allow the stored list a lead engine is. ADR-0022 records the one use it has.

**Uploading an Overture CSV as a `targets` list.** Works today for a list somebody already filtered; it has no sectors, no licence on the row and no screen for people's own businesses.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/places_overture.py`](../../backend/phiuto/places_overture.py) | The export query, the import and its filters, the adapter, the category table |
| [`../../backend/phiuto/places_osm.py`](../../backend/phiuto/places_osm.py) | The sector words shared with it; the configurable Overpass address |
| [`../../backend/phiuto/sources.py`](../../backend/phiuto/sources.py) | Where both are added to a run |
| [`../../backend/tests/test_places_overture.py`](../../backend/tests/test_places_overture.py) | The filters, the queries, the switches, on hand-made files |
| [`0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md`](0012-sweden-first-bulk-register-job-ads-linkedin-via-search.md) | The pattern: a locally imported index with the boundary at ingestion |
