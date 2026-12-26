# ADR-0022 — Google Maps is a check on one lead, never a source: a place ID is the only thing kept

**Status:** Accepted (2026-12-25) — built and tested against a mock transport; **never run live** (there is no key), and it
rests on our own reading of Google's terms, which Google has not confirmed.
**Decided:** 2026-12-25
**Review trigger:** the first real key (run one check and compare the answer's shape, the price class and the error codes
with what `phiuto/places_google.py` assumes); any change to the Google terms or price list named below; a written answer
from Google about prospecting; any wish to show the check to a client or a visitor.

> **Update 2026-12-25:** "a link is dropped after 365 days" needs the when. The check removes every link past that age
> when the button is next pressed, on any lead; a running local server removes them once a day, and
> `python -m phiuto admin sweep` when asked. An erasure also removes the links of the erased person's company domains.

> **Update 2026-12-26:** the request for a place ID is sent only where the caps leave room for the details request it is
> made for, so no name is sent for an ID that could not be used.

## Context

A seller looking at a lead may want to know whether the business is still where and what its site says. Google Maps knows.
The terms decide what may be done with that. The operator is billed in the EEA (Sweden), so a new integration falls under
the Google Maps Platform EEA Terms of Service and EEA Service Specific Terms
([terms](https://cloud.google.com/terms/maps-platform/eea),
[service terms](https://cloud.google.com/terms/maps-platform/eea/maps-service-terms),
[Permitted Uses](https://cloud.google.com/terms/maps-platform/eea-places-api-permitted-uses); read December 2026):

* EEA TOS 3.3.2(a)–(c): no scraping, storing or re-hosting of Google Maps Content outside the service, no caching beyond
  what the service terms allow, no content created from it and no use of it to train or test a model.
* Service terms A.3: a `place_id` may be kept. B.15.4: latitude and longitude for 30 days.
* Service terms B.15.1: apart from those three, nothing from the Places API may be used with any map.
* Service terms B.15.2: apart from those three, it may only be used as the Permitted Uses say. No. 3 is "enable Customers
  to visualize and manage Places content related to a sales team's customers or opportunities". None of the nine is
  finding prospects.
* EEA TOS 3.2.2: the application's terms must say it includes Google Maps features and content, under the Google Maps End
  User Additional Terms and the Google Privacy Policy. 4.2: no end user's personal data is given to Google.

## Decision

A person presses **Check on Google Maps** on one lead's dossier. Nothing else calls it: no run, schedule or model.

1. **Link** (first time only): Text Search with the field mask `places.id` alone — the free price class — sends the
   company's name and town, its country as a region code, and asks for one result. The match is unverified (no name comes
   back), so the screen calls it a possible match and offers to remove it.
2. **Show**: Place Details with exactly `id,displayName,businessStatus,googleMapsUri,attributions` (the "Pro" price
   class), live, answered with `Cache-Control: no-store`, in a panel of its own with no map, attributed "Google Maps"
   plus the third parties Google names.
3. **Keep** the place ID, the dates, the run and request counts (`place_links`, `place_usage` in `phiuto/tables.py`), and
   nothing else: the other fields are never written, logged, exported, put in a lead or given to a model. A link is
   dropped after 365 days or on request; one older than that is looked up afresh.
4. **Send nothing personal**: a company whose name reads as a person's, or holds a contact detail or a personal identity
   number, is refused before anything is counted or sent.
5. **Bound the spend**: a fixed table of mask → price class → counter (a mask not in it is refused); places under the
   per-run and per-month caps are taken in one transaction before the request; no retry; a 403 or 429 stops the check
   until the process restarts.
6. **Off by default**: on only with `GOOGLE_MAPS_API_KEY`, `PHIUTO_GOOGLE_MAPS_CHECK` and
   `PHIUTO_GOOGLE_MAPS_TERMS_ACK`, in local mode. Hosted and public servers refuse to start with the key or the switch;
   offline mode sends nothing.

The prices and free allowances behind the default caps (Place Details Pro about US$17 per 1,000 after 5,000 free a month,
Enterprise about US$20 after 1,000, ID-only Text Search free) were read in December 2026 from excerpts of pages that could
not be opened, and have **not been re-verified**. The caps count this program's requests only; a daily quota in Google's
console is the only stop outside it.

**Never run live.** No request has reached Google: the response shapes, the error codes and the price classes are taken
from Google's published API description and the pages above, and every test uses a mock transport.

## Not built

* A map, coordinates, or anything from OpenStreetMap beside Google's content (B.15.1).
* Website, rating or review fields: more of Google's content, and a dearer price class.
* A refresh job for old IDs (Google advises refreshing after 12 months): a year-old link is simply searched again.
* The check for hosted or public runs: a client's or visitor's use would need Google's terms passed on to them and a
  processor entry read and signed.

**Dormant: finding companies with Places.** It becomes a question again only if Google confirms **in writing** that using
`websiteUri` from a search to find and research a prospect, and keeping what was read from the company's own site with the
place ID, is within the EEA terms. Without that, no code for it is written or exposed.

## Alternatives considered

**Discovery by Places** (search a sector in a town, crawl each result's website). The strongest source there is, and not a
Permitted Use: B.15.2 with 3.3.2(a). Storing the domain it returned would also break 3.3.2(b). Companies are found
through open registers and OpenStreetMap instead (ADR-0010, ADR-0012).

**Scraping Google Maps.** Forbidden outright (3.3.2(a)) and evasion besides; `PHIUTO_STEALTH` stays off.

**Storing the details with the lead.** It would save a request on every look and put them in the CSV and CRM exports —
exactly what 3.3.2(a)(iii) and (b) name. Only the ID is kept.

**Embedding a map or a Places widget.** A map brings B.15.1 (no Places content beside it) and a browser key; the Places UI
Kit is exempt from the allow-list but loads Google's script into a page whose policy allows only its own.

**Asking Google for more than an ID at link time** (name and address, to confirm the match). A billed search to fetch what
the details call then returns live anyway.

## Key files

| Path | Why it matters here |
|---|---|
| [`../../backend/phiuto/places_google.py`](../../backend/phiuto/places_google.py) | The two requests, the mask table, the caps, what may be sent, the operator notice |
| [`../../backend/phiuto/api/places.py`](../../backend/phiuto/api/places.py) | The press and the unlink, the owner's routes only |
| [`../../backend/phiuto/tables.py`](../../backend/phiuto/tables.py) | The only two things kept |
| [`../../backend/tests/test_places_google.py`](../../backend/tests/test_places_google.py) | Each rule, against a mock transport |
