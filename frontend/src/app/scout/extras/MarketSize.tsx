import { ExternalLink, formatCount } from "../ui";
import { arr, cap, count, countryCodes, countryName, dateOf, hostOf, link, listed, num, str, strs } from "./read";
import { CLAIM, LIST, Panel, Row, Small, SubHeading, Vacant, type PanelProps } from "./shared";
import type { MarketBand, MarketContextLine, MarketSizeFact, MarketUnit } from "./types";

/**
 * "Your market": how many companies official statistics count in the segment the scout searched,
 * and up to three public figures about that market. Every figure is set with what the licence and
 * honesty ask for beside it: the dataset, the year, the publisher's own update date, the credit line
 * and licence, and a link to the public table (its host printed beside the words).
 *
 * These are aggregates about a market, never about a company: no lead's name or figure is ever
 * put in a sentence with them. What the scout itself did is the backend's ONE run-wide sentence
 * (`RunResult.market_scout`, from `state.counted` and `state.fetched_ok`): it is shown verbatim, once,
 * under the card, and never composed here from anything else, so there is one source of truth and no
 * per-market clause that could read as a share of that market. `omitted` says which markets were
 * asked for and not counted ("not shown: IS") and `contextFor` which markets have why-now figures.
 *
 * The rules from INTEGRATION-marketsize §7, as applied: Norway is counted in establishments (the
 * unit is said, not implied), "about" when the division is approximate, "not designated official
 * statistics" when the table is not, "estimated" or "provisional" by a flagged figure, "includes sole
 * traders and units with no employees" when the band starts at 0, and the attribution stays next to
 * each figure because a CC BY licence needs credit plus the note of the change. Blue marks a fact read
 * straight from the publisher, with its source and year.
 *
 * Client tree only (it calls ui.tsx helpers): mount it from Results, as LeadDossier is.
 */

type Size = {
  key: string;
  claim: string;
  segment: string;
  publisher: string;
  link: { href: string; words: string };
  year: number;
  qualifier: string;
  updated: string;
  credit: string;
  notes: string;
  population: string;
};

/** The publisher's own flags as words: p provisional, e estimated, b a break in the series. */
function flagWords(flags: unknown): string {
  const f = strs(flags, 4);
  return listed(
    [f.includes("p") ? "provisional" : f.includes("e") ? "estimated" : "", f.includes("b") ? "with a break in the series" : ""].filter(Boolean),
  );
}

/** "Statistics Sweden (SCB)" reads "Statistics Sweden" in a link. */
function shortPublisher(publisher: string): string {
  return publisher.replace(/\s*\([^)]*\)\s*$/, "") || publisher;
}

function unitOf(value: unknown): MarketUnit | null {
  return value === "enterprises" || value === "establishments" ? value : null;
}

function bandWords(band: MarketBand): string {
  const lower = count(band.lower);
  const upper = count(band.upper);
  const n = count(band.count);
  if (lower === null || n === null) return "";
  return `${upper === null ? `${lower}+` : `${lower}-${upper}`} (${formatCount(n)})`;
}

function readSize(raw: MarketSizeFact, index: number): Size | null {
  const n = count(raw.count);
  const unit = unitOf(raw.unit);
  const year = count(raw.year);
  const place = countryName(raw.country) || str(raw.country, 40);
  const publisher = str(raw.publisher, 100);
  const dataset = str(raw.dataset, 60);
  if (n === null || unit === null || year === null || !place || !publisher || !dataset) return null;

  const nace = str(raw.nace, 12);
  const label = str(raw.nace_label, 160);
  const band = str(raw.size_band, 60);
  const where = nace ? `NACE division ${nace}${label ? `, ${label}` : ""}` : label;
  const segment = [band ? cap(band) : "", where].filter(Boolean).join(" in ").replace(/[.\s]+$/, "");

  const notes: string[] = [];
  if (unit === "establishments") notes.push("This counts establishments (sites), not enterprises.");
  if (count(raw.min_employees) === 0) notes.push("This includes sole traders and units with no employees.");
  if (raw.approximate === true) notes.push("About: the industry classes changed between versions of the classification, so this division's edges are approximate.");
  if (raw.official === false) notes.push("Not designated official statistics.");
  const employees = count(raw.employees);
  if (employees !== null) {
    const words = flagWords(raw.employee_flags);
    notes.push(`${formatCount(employees)} people are employed in them${words ? ` (${words})` : ""}.`);
  }
  const bands = arr<MarketBand>(raw.bands).map(bandWords).filter(Boolean);
  if (bands.length > 1) notes.push(`Added up from the size classes ${listed(bands)}.`);

  const licence = str(raw.licence, 160);
  const credit = [str(raw.attribution, 240), licence ? `Licence: ${licence}.` : ""].filter(Boolean).join(" ");

  return {
    key: `${str(raw.country, 8)}-${dataset}-${index}`,
    claim: `${place}: ${raw.approximate === true ? "about " : ""}${formatCount(n)} ${unit}`,
    segment,
    publisher,
    link: { href: link(raw.source_url), words: `${shortPublisher(publisher)} table ${dataset}` },
    year,
    qualifier: flagWords(raw.flags),
    updated: dateOf(raw.updated),
    credit,
    notes: notes.join(" "),
    population: str(raw.population, 360),
  };
}

type Line = { key: string; text: string; scope: string; link: { href: string; words: string }; year: number; updated: string; credit: string };

function readLine(raw: MarketContextLine, index: number): Line | null {
  const text = str(raw.text, 320);
  const dataset = str(raw.dataset, 60);
  const year = count(raw.year);
  if (!text || !dataset || year === null || num(raw.value) === null) return null;
  const source = link(raw.source_url);
  const licence = str(raw.licence, 200);
  return {
    key: `${dataset}-${str(raw.indicator, 40)}-${index}`,
    text,
    scope: str(raw.scope, 400).replace(/[.\s]+$/, ""),
    link: { href: source, words: `${/(^|\.)europa\.eu$/.test(hostOf(source)) ? "Eurostat" : "Public statistics"} table ${dataset}` },
    year,
    updated: dateOf(raw.updated),
    credit: [str(raw.attribution, 240), licence ? `Licence: ${licence}.` : ""].filter(Boolean).join(" "),
  };
}

/** The source line under a figure: the table as a link, the year and when the publisher last updated it. */
function SourceLine({ link, year, qualifier, updated }: { link: { href: string; words: string }; year: number; qualifier?: string; updated: string }) {
  return (
    <Small>
      <ExternalLink href={link.href}>{link.words}</ExternalLink>, {year}
      {qualifier ? `, ${qualifier}` : ""}.{updated ? ` Updated ${updated}.` : ""}
    </Small>
  );
}

export function MarketSize({
  sizes,
  context,
  omitted,
  contextFor,
  scoutSentence,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `RunResult.market_size`: one figure per target market, in the order asked. */
  sizes?: readonly MarketSizeFact[] | null | undefined;
  /** `RunResult.market_context`: up to three why-now lines per market. */
  context?: readonly MarketContextLine[] | null | undefined;
  /** `RunResult.market_omitted`: ISO codes asked for and not counted. */
  omitted?: readonly string[] | null | undefined;
  /** `RunResult.market_context_for`: the markets that were asked for why-now figures. */
  contextFor?: readonly string[] | null | undefined;
  /** `RunResult.market_scout`: the backend's one sentence about the scout's own work. Shown verbatim; "" or omitted is absent. */
  scoutSentence?: string | null | undefined;
}) {
  const figures = arr<MarketSizeFact>(sizes).flatMap((raw, i) => readSize(raw, i) ?? []);
  const lines = arr<MarketContextLine>(context).flatMap((raw, i) => readLine(raw, i) ?? []);
  if (!figures.length && !lines.length) return <Vacant title="Your market" level={headingLevel} bare={bare} message={whenEmpty} />;

  const notCounted = countryCodes(omitted);
  const whyNowFor = countryCodes(contextFor);
  const scoutWords = str(scoutSentence, 400);

  return (
    <Panel title="Your market" level={headingLevel} bare={bare}>
      <Small style={{ marginBottom: "var(--space-2)" }}>
        Figures about the market as a whole, from public statistics. They say nothing about any one company in this scout, and the scout did not draw
        its companies from these counts.
      </Small>

      {figures.length ? (
        <>
          <SubHeading level={headingLevel}>Companies in the segment</SubHeading>
          <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
            {figures.map((f) => (
              <Row key={f.key} verdict="check" context={`Read from ${f.publisher}.`}>
                <p style={CLAIM}>{f.claim}</p>
                {f.segment ? <Small>{f.segment}.</Small> : null}
                <SourceLine link={f.link} year={f.year} qualifier={f.qualifier} updated={f.updated} />
                {f.notes ? <Small>{f.notes}</Small> : null}
                {f.population ? <Small>What is counted: {f.population}</Small> : null}
                {f.credit ? <Small>{f.credit}</Small> : null}
              </Row>
            ))}
          </ul>
        </>
      ) : null}

      {notCounted.length ? <Small style={{ marginTop: "var(--space-3)" }}>Markets not shown: {notCounted.join(", ")}.</Small> : null}

      {lines.length ? (
        <>
          <SubHeading level={headingLevel}>Other public figures</SubHeading>
          {whyNowFor.length ? <Small>Why-now figures for: {whyNowFor.join(", ")}.</Small> : null}
          <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
            {lines.map((l) => (
              <Row key={l.key} verdict="check" context="Read from public statistics.">
                <p style={CLAIM}>{l.text}</p>
                {l.scope ? <Small>Scope: {l.scope}.</Small> : null}
                <SourceLine link={l.link} year={l.year} updated={l.updated} />
                {l.credit ? <Small>{l.credit}</Small> : null}
              </Row>
            ))}
          </ul>
        </>
      ) : null}

      {scoutWords ? <Small style={{ marginTop: "var(--space-4)" }}>{scoutWords}</Small> : null}
    </Panel>
  );
}
