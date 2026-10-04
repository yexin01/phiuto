import type { ReactNode } from "react";

import { Mark } from "@/components/Proof";

import { DATA_FONT, ExternalLink, Pill, formatCount, plural } from "../ui";
import { arr, count, countryName, hostOf, link, listed, record, str, yearOf } from "./read";
import { CLAIM, Framed, LIST, Panel, Row, Small, Vacant, type PanelProps } from "./shared";
import type { CurrencyFact, Headcount, LocaleFact, Motion, MotionEvidence, OrgDecl, SiteBasis, SiteFacts } from "./types";

/**
 * "What their site says": the markets, currencies, way of selling and self-declared identity that
 * the company's own pages state, read from pages the scout had already fetched (no request of its
 * own). Everything here is the company describing itself, so the palette says so: graphite and a
 * dotted underline, never the blue pencil. Blue is for a claim checked against a source, and a site
 * that says it sells in Norway has not been checked by anyone.
 *
 * The rules from INTEGRATION-sitefacts §3, §8 and §10.5, as applied:
 *  - `markets` holds only the countries the site has a language version for (hreflang): every entry is
 *    declared. A country named only by the page's own language tags (`page_locales`, bases `html_lang`
 *    or `og_locale`) is weak, often a CMS default: it is shown apart, in words that say so, and never
 *    as a market the company addresses. A country read only off the domain's country code (basis
 *    `tld`) is inferred, not stated, and is a third row of its own: it says where a domain is
 *    registered, not where a company sells;
 *  - the headcount is labelled "Self-declared" beside the number, and the whole identity block sits in
 *    a frame labelled "Site says" with the host it was read from, never in Phiuto's voice;
 *  - a currency whose code arrived empty (a public net withheld it) is hidden, not shown blank;
 *  - `has_public_pricing` null is "not checked" and says nothing, and false says only that the pricing
 *    page's HTML shows no amounts (a page can draw them by script), never that pricing is hidden;
 *  - the sentences are composed from codes and fixed labels, never from a page's own words. The page
 *    text shown is the company's own name, place and founding year, in the "Site says" frame;
 *  - VAT, LEI, DUNS and profile links are company identifiers this panel does not print.
 *
 * "Price" is a word this panel avoids in its own copy on purpose (the engine's visitor filter treats
 * it as a money word); the panel says "pricing" and "amount". Client tree only (it calls ui.tsx
 * helpers): mount it from the lead dossier.
 */

const BASIS_WORDS: Record<SiteBasis, string> = {
  hreflang: "the language versions it offers",
  html_lang: "the language its page declares",
  og_locale: "its sharing locale, which is often only a site default",
  tld: "the country code of its web address, a weak hint",
  price_on_page: "an amount on a page",
  jsonld_price_currency: "the currency named in its product markup",
  jsonld_offer: "an offer listed in its markup",
  pricing_page: "amounts on its pricing page",
};

const MOTION: Record<Exclude<Motion, "unknown">, { label: string; says: string }> = {
  self_serve: { label: "Self-serve", says: "Their site invites sign-up." },
  sales_led: { label: "Sales-led", says: "Their site asks for a demo or a sales contact." },
  mixed: { label: "Both self-serve and sales-led", says: "Their site invites sign-up and also asks for a demo or a sales contact." },
};

function basesOf(value: unknown): SiteBasis[] {
  return Array.isArray(value) ? value.filter((b): b is SiteBasis => typeof b === "string" && Object.hasOwn(BASIS_WORDS, b)) : [];
}

/** The words for a set of bases, each once, in the order first met. */
function wordsOf(bases: readonly SiteBasis[]): string {
  return listed([...new Set(bases.map((b) => BASIS_WORDS[b]))]);
}

/** The pages a fact was read on. */
function urlsOf(evidence: unknown): string[] {
  return arr<{ url?: unknown }>(evidence).map((e) => link(e.url)).filter((u) => hostOf(u));
}

/** The first page any of these facts was read on, as a link that prints its host, or null. */
function sourceOf(...groups: readonly string[][]): ReactNode {
  const url = groups.flat()[0];
  return url ? <ExternalLink href={url} /> : null;
}

function headcountWords(raw: unknown): string {
  const hc = record<Headcount>(raw);
  if (!hc) return "";
  const value = count(hc.value);
  const min = count(hc.min);
  const max = count(hc.max);
  if (value !== null) return `about ${formatCount(value)} people`;
  if (min !== null && max !== null) return `${formatCount(min)}-${formatCount(max)} people`;
  if (min !== null) return `${formatCount(min)}+ people`;
  if (max !== null) return `up to ${formatCount(max)} people`;
  return "";
}

const quoted = (words: string) => `“${words}”`;

type Market = { name: string; bases: SiteBasis[]; urls: string[] };

/** The countries as a sentence part: the first twelve, then how many more, so a long list is never cut in silence. */
function namesOf(markets: readonly Market[], most = 12): string {
  const names = markets.map((m) => m.name);
  const more = names.length - most;
  return listed(more > 0 ? [...names.slice(0, most), `${more} more`] : names);
}

type Currency = { code: string; onPricingPage: boolean; bases: SiteBasis[]; urls: string[] };

export function CompanyFacts({
  site,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `Lead.site`. */
  site?: SiteFacts | null | undefined;
}) {
  const s = record<SiteFacts>(site);

  // markets: `markets` holds the language versions the site offers (all declared); `page_locales` holds the
  // countries named only by the page's own tags (weak) or only by the domain's country code (inferred)
  const localesOf = (value: unknown): Market[] =>
    arr<LocaleFact>(value).flatMap((m) => {
      const name = countryName(m.code);
      return name ? [{ name, bases: basesOf(m.bases), urls: urlsOf(m.evidence) }] : [];
    });
  const declared = localesOf(s?.markets);
  const pageLocales = localesOf(s?.page_locales);
  const byTag = pageLocales.filter((m) => m.bases.some((b) => b === "html_lang" || b === "og_locale"));
  // an entry whose only bases are ones this panel has no words for is dropped, not worded as something it is not
  const byDomain = pageLocales.filter((m) => !byTag.includes(m) && m.bases.includes("tld"));

  // currencies: a code that is not three capital letters was withheld, or is not a currency
  const currencies: Currency[] = arr<CurrencyFact>(s?.currencies)
    .flatMap((c) => {
      const code = str(c.code, 8);
      return /^[A-Z]{3}$/.test(code) ? [{ code, onPricingPage: c.on_pricing_page === true, bases: basesOf(c.bases), urls: urlsOf(c.evidence) }] : [];
    })
    .slice(0, 8);
  const onPricing = currencies.filter((c) => c.onPricingPage).map((c) => c.code);

  const motion = s && s.motion !== "unknown" && Object.hasOwn(MOTION, s.motion) ? MOTION[s.motion as Exclude<Motion, "unknown">] : null;
  const evidence = arr<MotionEvidence>(s?.motion_evidence);
  const phrases = (kind: MotionEvidence["kind"]) => [...new Set(evidence.filter((e) => e.kind === kind).map((e) => str(e.phrase, 60)).filter(Boolean))].slice(0, 3);
  const signUp = phrases("self_serve");
  const demo = phrases("sales_led");
  const motionUrls = evidence.map((e) => link(e.url)).filter((u) => hostOf(u));

  const pricingUrl = link(s?.pricing_url);
  // true / false / null: null is "not checked" and says nothing, apart from a pricing page that was not read
  const pricing: { claim: string; note: string } | null =
    s?.has_public_pricing === true
      ? { claim: "Pricing is public.", note: "" }
      : s?.has_public_pricing === false && s.pricing_page_read === true
        ? {
            claim: "No amounts appear on the pricing page the scout read.",
            note: "The scout read the page's HTML. A page can draw amounts by script, so this does not show that pricing is hidden.",
          }
        : s && s.pricing_page_read !== true && pricingUrl
          ? { claim: "Their site has a pricing page, which the scout did not read.", note: "" }
          : null;

  const org = record<OrgDecl>(s?.org);
  const orgName = str(org?.legal_name, 120) || str(org?.name, 120);
  const place = [str(org?.locality, 80), countryName(org?.country)].filter(Boolean).join(", ");
  const founded = yearOf(org?.founding_date);
  const people = headcountWords(org?.number_of_employees);
  const orgHost = hostOf(link(org?.source_url)) || hostOf(link(org?.url));
  const hasOrg = Boolean(orgName || place || founded || people);

  const hasRows = declared.length > 0 || byTag.length > 0 || byDomain.length > 0 || currencies.length > 0 || motion !== null || pricing !== null;
  if (!s || (!hasRows && !hasOrg)) return <Vacant title="What their site says" level={headingLevel} bare={bare} message={whenEmpty} />;

  const pages = count(s.pages_read);

  return (
    <Panel title="What their site says" level={headingLevel} bare={bare}>
      <Small style={{ marginBottom: "var(--space-2)" }}>
        {pages ? `Read from ${plural(pages, "page")} on their own site. ` : ""}What a company&apos;s own site says about itself is declared, not checked.
      </Small>

      {hasRows ? (
        <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
          {declared.length ? (
            <Row>
              <p style={CLAIM}>
                Markets they address: <Mark kind="infer">{namesOf(declared)}</Mark>
              </p>
              <Small>
                Declared by their own site: {BASIS_WORDS.hreflang}. {sourceOf(...declared.map((m) => m.urls))}
              </Small>
            </Row>
          ) : null}

          {byTag.length ? (
            <Row>
              <p style={CLAIM}>
                Named only by the language tags of their page, which are often a site default: <Mark kind="infer">{namesOf(byTag)}</Mark>
              </p>
              <Small>
                Read from {wordsOf(byTag.flatMap((m) => m.bases.filter((b) => b !== "tld")))}. That does not show that they sell there.{" "}
                {sourceOf(...byTag.map((m) => m.urls))}
              </Small>
            </Row>
          ) : null}

          {byDomain.length ? (
            <Row>
              <p style={CLAIM}>
                Inferred from the country code of their web address: <Mark kind="infer">{namesOf(byDomain)}</Mark>
              </p>
              <Small>
                A country-code domain is a weak hint of where a company is based. It does not show that they sell there.{" "}
                {sourceOf(...byDomain.map((m) => m.urls))}
              </Small>
            </Row>
          ) : null}

          {currencies.length ? (
            <Row>
              <p style={CLAIM}>
                Currencies on their site: <Mark kind="infer">{listed(currencies.map((c) => c.code))}</Mark>
              </p>
              <Small>
                Read from {wordsOf(currencies.flatMap((c) => c.bases))}.{onPricing.length ? ` On their pricing page: ${listed(onPricing)}.` : ""}{" "}
                {sourceOf(...currencies.map((c) => c.urls))}
              </Small>
            </Row>
          ) : null}

          {motion ? (
            <Row>
              <p style={CLAIM}>
                How they sell: <Mark kind="infer">{motion.label}</Mark>
              </p>
              <Small>
                {motion.says}
                {signUp.length ? ` Sign-up wording: ${listed(signUp.map(quoted))}.` : ""}
                {demo.length ? ` Demo wording: ${listed(demo.map(quoted))}.` : ""} {sourceOf(motionUrls)}
              </Small>
            </Row>
          ) : null}

          {pricing ? (
            <Row>
              <p style={CLAIM}>
                <Mark kind="infer">{pricing.claim}</Mark>
              </p>
              {pricing.note ? <Small>{pricing.note}</Small> : null}
              {hostOf(pricingUrl) ? (
                <Small>
                  <ExternalLink href={pricingUrl}>Their pricing page</ExternalLink>
                </Small>
              ) : null}
            </Row>
          ) : null}
        </ul>
      ) : null}

      {hasOrg ? (
        <Framed
          label={
            <>
              Site says
              {orgHost ? (
                <>
                  , read from <span style={{ fontFamily: DATA_FONT, fontWeight: 400 }}>{orgHost}</span>
                </>
              ) : null}
            </>
          }
        >
          <ul style={LIST}>
            {orgName ? (
              <li>
                <p style={CLAIM}>{orgName}</p>
              </li>
            ) : null}
            {place ? (
              <li>
                <Small>{place}</Small>
              </li>
            ) : null}
            {founded ? (
              <li>
                <Small>Founded {founded}</Small>
              </li>
            ) : null}
            {people ? (
              <li>
                <Small>
                  Headcount: {people}{" "}
                  <Pill tone="graphite" style={{ whiteSpace: "normal" }}>
                    Self-declared
                  </Pill>
                </Small>
              </li>
            ) : null}
          </ul>
        </Framed>
      ) : null}
    </Panel>
  );
}
