import { Mark } from "@/components/Proof";

import type { CompetitorView, Evidence } from "../types";
import { ExternalLink } from "../ui";
import { dnsHitsOf } from "./data";
import { arr, cap, categoryLabel, dateOf, hostOf, link, listed, record, str, vendorKey } from "./read";
import { CLAIM, DATUM, LIST, Panel, Row, Small, SubHeading, SUPPORT, Vacant, type PanelProps } from "./shared";
import type { DnsBasis, DnsStack, DnsVendor, SiteVendor } from "./types";

/**
 * "What they run": the e-mail platform and the vendors a company's stack names, and where each was
 * seen. Two kinds of basis, said in words beside every line:
 *  - "their DNS record": an MX or SPF record on the company's own domain. Read from a public source,
 *    so it wears the blue tick, with the record's rule-table host in the data font;
 *  - "declared on their site": a script or tag its own pages load. The company controls it, so it
 *    is graphite with a dotted underline, like every self-declared fact. A vendor found both ways is
 *    one line with both bases.
 * A DNS verification (TXT) record is only "may once have had an account": graphite, and said to be
 * possibly old, because such tokens outlive the account.
 *
 * Absence is said only when `complete` is true, and as "not named in their DNS records", never "they
 * do not use it": an unmapped third party's include is skipped even in a whole read. A partial read
 * shows what it found and says it may be partial.
 *
 * Competing products: a competitor view that a DNS record made or strengthened is listed, and taken
 * as the reason to get in touch (the highlighter) ONLY when `highlightCompetitor` is true and the
 * record was read (grounded, dated, not low confidence). The highlighter is at most one per lead, so
 * the host passes `highlightCompetitor` only when no signal has already taken it
 * (`!reasonToCall(lead)`), and only the first such hit takes it.
 *
 * A DNS link opens Google's full public answer for that name, so it is a link only on a finding.
 * Client tree only (it calls ui.tsx helpers): mount it from the lead dossier.
 */

const BASIS_WORDS: Record<DnsBasis, string> = { MX: "MX record", "SPF include": "SPF record", "TXT verification": "DNS verification record" };

type Entry = { vendor: string; category: string; basis: DnsBasis; hint: string; observed: boolean; url: string };
type Seen = { vendor: string; category: string; how: string; url: string };
type Group = { key: string; vendor: string; category: string; dns: Entry[]; site: Seen[] };

function dnsBasisOf(value: unknown): DnsBasis | null {
  return value === "MX" || value === "SPF include" || value === "TXT verification" ? value : null;
}

function readDns(raw: DnsVendor | null): Entry | null {
  if (!raw) return null;
  const vendor = str(raw.vendor, 80);
  const basis = dnsBasisOf(raw.basis);
  if (!vendor || basis === null) return null;
  return { vendor, category: categoryLabel(raw.category), basis, hint: str(raw.record_hint, 100), observed: raw.mapping === "observed", url: link(raw.source_url) };
}

function readSeen(raw: SiteVendor): Seen | null {
  const vendor = str(raw.vendor, 80);
  if (!vendor) return null;
  return { vendor, category: categoryLabel(raw.category), how: str(raw.basis, 120), url: link(raw.url) };
}

/** A record that says a service is set up: an MX or an SPF record, read from the company's own DNS. */
function isRecord(entry: Entry): boolean {
  return entry.basis !== "TXT verification";
}

function groupsOf(vendors: Entry[], seen: Seen[]): Group[] {
  const byVendor = new Map<string, Group>();
  const at = (vendor: string, category: string): Group => {
    const key = vendorKey(vendor) || vendor;
    const found = byVendor.get(key);
    if (found) {
      if (!found.category) found.category = category;
      return found;
    }
    const made: Group = { key, vendor, category, dns: [], site: [] };
    byVendor.set(key, made);
    return made;
  };
  for (const e of vendors) at(e.vendor, e.category).dns.push(e);
  for (const s of seen) at(s.vendor, s.category).site.push(s);
  // read from a record first, then what the site declares, then a verification token that may be old
  const rank = (g: Group) => (g.dns.some(isRecord) ? 0 : g.site.length ? 1 : 2);
  return [...byVendor.values()].sort((a, b) => rank(a) - rank(b));
}

type Hit = { key: string; name: string; how: string; confidence: string; read: string; url: string; checked: boolean };

function hitsOf(views: unknown): Hit[] {
  return dnsHitsOf(views).flatMap((view: CompetitorView, i) => {
    const name = str(view.competitor, 80);
    if (!name || view.present !== true) return [];
    const evidence = arr<Evidence>(view.evidence).find((e) => hostOf(e.url) === "dns.google");
    const basis = str(view.basis, 120);
    const confidence = view.confidence === "high" || view.confidence === "moderate" || view.confidence === "low" ? view.confidence : "";
    const read = dateOf(evidence?.fetched_at);
    return [
      {
        key: `${i}-${name}`,
        name,
        how: /\bMX\b/i.test(basis) ? "MX record" : /\bSPF\b/i.test(basis) ? "SPF record" : "DNS record",
        confidence,
        read,
        url: link(evidence?.url),
        // read by the scout and dated: the only kind of hit that may wear blue, or the highlighter
        checked: evidence?.grounded === true && read !== "" && confidence !== "low",
      },
    ];
  });
}

export function StackFacts({
  dns,
  siteVendors,
  competitors,
  highlightCompetitor = false,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `Lead.dns`. */
  dns?: DnsStack | null | undefined;
  /** What the company's own pages load (`Lead.stack`, C2). Omit until it is on the wire. */
  siteVendors?: readonly SiteVendor[] | null | undefined;
  /** `Lead.competitor_view`: the views a DNS record made or strengthened are picked out here. */
  competitors?: readonly CompetitorView[] | null | undefined;
  /** May the highlighter land on a DNS-checked competitor? Pass `!reasonToCall(lead)`. */
  highlightCompetitor?: boolean | undefined;
}) {
  const stack = record<DnsStack>(dns);
  const read = stack !== null && str(stack.domain, 253) !== "";
  const complete = read && stack?.complete === true;

  const email = read ? readDns(record<DnsVendor>(stack?.email_provider)) : null;
  const vendors = read
    ? arr<DnsVendor>(stack?.vendors).flatMap((raw) => {
        const entry = readDns(raw);
        // the e-mail platform has its own line
        return entry && !(email && vendorKey(entry.vendor) === vendorKey(email.vendor) && entry.basis === email.basis) ? [entry] : [];
      })
    : [];
  const seen = arr<SiteVendor>(siteVendors).flatMap((raw) => readSeen(raw) ?? []);
  const groups = groupsOf(vendors, seen);
  const hits = hitsOf(competitors);

  // a complete read that names nothing is a finding; a partial one that names nothing is not
  const shownNothing = !email && !groups.length && !hits.length;
  if (shownNothing && !complete) return <Vacant title="What they run" level={headingLevel} bare={bare} message={whenEmpty} />;

  const lift = highlightCompetitor ? hits.find((h) => h.checked) : undefined;
  const observed = [email, ...vendors].some((e) => e?.observed === true);
  const day = read ? dateOf(stack?.checked_at) : "";

  return (
    <Panel title="What they run" level={headingLevel} bare={bare}>
      {shownNothing ? (
        <Small>Nothing is named in their DNS records that the scout recognises.</Small>
      ) : (
        <>
          {email || groups.length ? (
            <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
              {email ? (
                <Row verdict={isRecord(email) ? "check" : "plain"} context={isRecord(email) ? "Read from their DNS records." : undefined}>
                  <p style={CLAIM}>
                    E-mail: <span style={{ fontWeight: 600 }}>{email.vendor}</span>
                  </p>
                  <Small>
                    {BASIS_WORDS[email.basis]}
                    {email.hint ? (
                      <>
                        , matched on <span style={DATUM}>{email.hint}</span>
                      </>
                    ) : null}
                    . {email.url ? <ExternalLink href={email.url}>DNS answer</ExternalLink> : null}
                  </Small>
                </Row>
              ) : null}
              {groups.map((g) => {
                const records = g.dns.filter(isRecord);
                const token = g.dns.filter((e) => !isRecord(e));
                const first = records[0] ?? token[0];
                const hints = [...new Set(records.map((e) => e.hint).filter(Boolean))].slice(0, 2);
                const words = [...new Set(records.map((e) => BASIS_WORDS[e.basis]))];
                const page = g.site[0];
                return (
                  <Row key={g.key} verdict={records.length ? "check" : "plain"} context={records.length ? "Read from their DNS records." : undefined}>
                    <p style={CLAIM}>
                      {records.length ? <span style={{ fontWeight: 600 }}>{g.vendor}</span> : <Mark kind="infer">{g.vendor}</Mark>}
                    </p>
                    <Small>
                      {[
                        g.category ? `${g.category}.` : "",
                        records.length ? `Named in their ${listed(words)}.` : "",
                        token.length ? "Has a DNS verification record, so it may once have had an account there. Such records can be old." : "",
                        page ? `Declared on their site${page.how ? ` (${page.how})` : ""}.` : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                    </Small>
                    {hints.length || first?.url || page?.url ? (
                      <Small>
                        {hints.length ? (
                          <>
                            Matched on{" "}
                            {hints.map((hint, i) => (
                              <span key={hint}>
                                {i ? ", " : ""}
                                <span style={DATUM}>{hint}</span>
                              </span>
                            ))}
                            .{" "}
                          </>
                        ) : null}
                        {first?.url ? <ExternalLink href={first.url}>DNS answer</ExternalLink> : null}
                        {first?.url && page?.url ? " " : null}
                        {page?.url ? (
                          <>
                            Seen on <ExternalLink href={page.url} />
                          </>
                        ) : null}
                      </Small>
                    ) : null}
                  </Row>
                );
              })}
            </ul>
          ) : null}

          {hits.length ? (
            <>
              <SubHeading level={headingLevel}>A product you compete with</SubHeading>
              <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
                {hits.map((hit) => (
                  <Row key={hit.key} verdict={hit.checked ? "check" : "plain"} context={hit.checked ? "Read from their DNS records." : undefined}>
                    <p style={CLAIM}>
                      {hit === lift ? <Mark kind="signal">{hit.name}</Mark> : <span style={{ fontWeight: 600 }}>{hit.name}</span>} is named in their {hit.how}.
                    </p>
                    {hit === lift ? (
                      <span style={{ ...SUPPORT, display: "block", fontWeight: 650, color: "var(--color-text)" }}>The reason to get in touch now.</span>
                    ) : null}
                    <Small>
                      {[hit.confidence ? `${cap(hit.confidence)} confidence.` : "", hit.read ? `Read ${hit.read}.` : "", "A record shows a service is set up, not how much it is used."]
                        .filter(Boolean)
                        .join(" ")}{" "}
                      {hit.url ? <ExternalLink href={hit.url}>DNS answer</ExternalLink> : null}
                    </Small>
                  </Row>
                ))}
              </ul>
            </>
          ) : null}

          {day || observed || stack?.spf_truncated === true || (read && !complete) ? (
            <div style={{ marginTop: "var(--space-3)", display: "grid", gap: "var(--space-1)" }}>
              {day ? <Small>Checked against their public DNS records on {day}.</Small> : null}
              {!complete && read ? <Small>The scout could not read every record, so this may be a partial list.</Small> : null}
              {stack?.spf_truncated === true ? <Small>Their SPF record was not read to the end (the lookup limit).</Small> : null}
              {observed ? <Small>Some record-to-vendor links were seen in live DNS, not in the vendor&apos;s own documentation.</Small> : null}
            </div>
          ) : null}
        </>
      )}
    </Panel>
  );
}
