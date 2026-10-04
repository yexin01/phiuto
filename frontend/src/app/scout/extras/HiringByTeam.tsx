import { Mark } from "@/components/Proof";

import { ExternalLink, Pill, formatCount } from "../ui";
import { arr, atLeast, count, dateOf, hostOf, link, record, str, strs } from "./read";
import { CLAIM, LIST, Panel, ReadFrom, Row, Small, SubHeading, SUPPORT, Vacant, type PanelProps } from "./shared";
import type { DepartmentHiring, HiringView, MatchingPosting } from "./types";

/**
 * "Hiring": what a company's own public job board says about who it is hiring, by team.
 *
 * The display rules from INTEGRATION-ats §7, each one a way not to say something false:
 *  - only the board is known (`postings_read` false): the board and a line saying no postings were
 *    read, never a count;
 *  - every count is POSTINGS, not distinct roles (a job listed once per region is several), so the
 *    panel says "open postings", never "open roles";
 *  - a board that only their own site links (`only_linked`: its token does not name the company and
 *    it states none) is "a job board their site links (not confirmed as theirs)", never "their job
 *    board", and what was read from it wears graphite, not the blue tick: nothing ties it to them;
 *  - a count the board may exceed (`n_open_at_least`) is "5+", and every department count with it is
 *    a floor; a department that is not listed is unknown, never zero;
 *  - no postings listed is "no postings were listed on {date}", never "not hiring";
 *  - matching postings are matched on the posting's title only; when not every posting was screened
 *    (`n_matching_at_least`) and none matched, nothing is said about matching at all;
 *  - a department "" reads "Other, or no department".
 *
 * A job title, a department and a location are the board's words, not Phiuto's: they sit in a frame
 * labelled with the board's host (ledger Rulings 34 and 45), and every posting link is an
 * `ExternalLink`, host printed beside it. The sentences here are composed from `vendor_label` and
 * `fetched_at`, not pasted from the engine's `basis`. Blue marks the count and the match count of a
 * board that is theirs: both were read from it on a stated day. The panel never takes the
 * highlighter: a matching posting is already a dated signal in the dossier's Timing, which is where
 * the one reason to call lives.
 *
 * Client tree only (it calls ui.tsx helpers): mount it from the lead dossier.
 */

type Team = { key: string; name: string; n: number; newest: string };
type Posting = { key: string; title: string; department: string; date: string; url: string };

function teamsOf(value: unknown): Team[] {
  return arr<DepartmentHiring>(value).flatMap((raw, i) => {
    const n = count(raw.n);
    if (n === null) return [];
    return [{ key: `${i}-${str(raw.department, 120)}`, name: str(raw.department, 120) || "Other, or no department", n, newest: dateOf(raw.newest) }];
  });
}

function postingsOf(value: unknown): Posting[] {
  return arr<MatchingPosting>(value).flatMap((raw, i) => {
    const title = str(raw.title, 160);
    if (!title) return [];
    return [{ key: `${i}-${title}`, title, department: str(raw.department, 120), date: dateOf(raw.date), url: link(raw.url) }];
  });
}

export function HiringByTeam({
  hiring,
  headingLevel = 4,
  bare = false,
  whenEmpty,
}: PanelProps & {
  /** `Lead.hiring`. */
  hiring?: HiringView | null | undefined;
}) {
  const h = record<HiringView>(hiring);
  const vendor = str(h?.vendor_label, 40);
  if (!h || !vendor) return <Vacant title="Hiring" level={headingLevel} bare={bare} message={whenEmpty} />;

  const board = link(h.board_url);
  const host = hostOf(board);
  const boardLink = <ExternalLink href={board}>{`${vendor} job board`}</ExternalLink>;
  const nOpen = h.postings_read === true ? count(h.n_open) : null;
  // nothing but a link on their own site ties the board to them: it is not "their job board"
  const linked = h.only_linked === true;
  const whose = "a job board their site links (not confirmed as theirs)";
  const boardWords = linked ? <Mark kind="infer">{whose}</Mark> : `their ${vendor} job board`;

  // only the board is known: say so, and never a count
  if (nOpen === null) {
    return (
      <Panel title="Hiring" level={headingLevel} bare={bare}>
        <ul style={LIST}>
          <Row context="Read from their own site.">
            <p style={CLAIM}>Their own site links a {vendor} job board.</p>
            <Small>The scout did not read its postings, so there is no count of open postings here. {board ? boardLink : null}</Small>
          </Row>
        </ul>
      </Panel>
    );
  }

  const openFloor = h.n_open_at_least === true;
  const day = dateOf(h.fetched_at);
  const teams = teamsOf(h.by_department);
  const postings = postingsOf(h.matching);
  const locations = strs(h.locations, 120);
  const matched = count(h.n_matching) ?? 0;
  const matchFloor = h.n_matching_at_least === true;
  const withheld = count(h.titles_withheld) ?? 0;
  const newest = dateOf(h.newest);

  return (
    <Panel title="Hiring" level={headingLevel} bare={bare}>
      <ul style={LIST}>
        <Row verdict={linked ? "plain" : "check"} context={linked ? `Read from ${whose}.` : "Read from their public job board."}>
          <p style={CLAIM}>
            {nOpen === 0 ? (
              <>
                No postings were listed on {boardWords}
                {day ? ` on ${day}` : ""}.
              </>
            ) : (
              <>
                {atLeast(nOpen, openFloor)} open {nOpen === 1 && !openFloor ? "posting" : "postings"} on {boardWords}.
              </>
            )}
          </p>
          <Small>
            {linked ? `Read from a public ${vendor} job board that their site links` : `Read from their public ${vendor} job board`}
            {day ? ` on ${day}` : ""}. {linked ? "The board does not say which company it is. " : ""}
            {board ? boardLink : null}
            {nOpen > 0 && newest ? ` The newest posting is from ${newest}.` : ""}
          </Small>
          {openFloor ? <Small>The board may list more than this, so treat every count here as a minimum.</Small> : null}
        </Row>
      </ul>

      {nOpen > 0 && teams.length ? (
        <>
          <SubHeading level={headingLevel}>Open postings by department</SubHeading>
          <ReadFrom host={host}>
            <ul style={LIST}>
              {teams.map((team) => (
                <li
                  key={team.key}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "minmax(0, 1fr) auto",
                    columnGap: "var(--space-4)",
                    alignItems: "baseline",
                    padding: "var(--space-1) 0",
                    borderBottom: "1px solid var(--color-hairline)",
                  }}
                >
                  <span style={{ ...CLAIM, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)" }}>
                    {team.name}
                    {team.newest ? <span style={{ ...SUPPORT, display: "block" }}>Newest {team.newest}</span> : null}
                  </span>
                  <span data-num style={{ fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650, color: "var(--color-text)" }}>
                    {atLeast(team.n, openFloor)}
                  </span>
                </li>
              ))}
            </ul>
          </ReadFrom>
          {openFloor ? <Small style={{ marginTop: "var(--space-2)" }}>A department that is not listed is unknown here, not zero.</Small> : null}
        </>
      ) : null}

      {nOpen > 0 && (matched > 0 || !matchFloor) ? (
        <>
          <SubHeading level={headingLevel}>Postings in the function you sell to</SubHeading>
          {matched > 0 ? (
            <>
              <ul style={LIST}>
                <Row verdict={linked ? "plain" : "check"} context={linked ? `Read from ${whose}.` : "Read from their public job board."}>
                  <p style={CLAIM}>
                    {atLeast(matched, matchFloor)} open {matched === 1 && !matchFloor ? "posting matches" : "postings match"} the role you sell to.
                  </p>
                  <Small>
                    Matched on the posting&apos;s title only.
                    {postings.length && matched > postings.length
                      ? ` Showing ${formatCount(postings.length)} of ${formatCount(matched)}: each title is listed once per department.`
                      : ""}
                  </Small>
                </Row>
              </ul>
              {postings.length ? (
                <ReadFrom host={host}>
                  <ul style={LIST}>
                    {postings.map((p) => (
                      <li key={p.key} style={{ padding: "var(--space-1) 0", borderBottom: "1px solid var(--color-hairline)" }}>
                        <span style={{ ...CLAIM, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)" }}>
                          <ExternalLink href={p.url}>{p.title}</ExternalLink>
                        </span>
                        {p.department || p.date ? (
                          <Small>{[p.department, p.date ? `First published ${p.date}` : ""].filter(Boolean).join(". ")}</Small>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                </ReadFrom>
              ) : null}
            </>
          ) : (
            <Small>No title on the board matches the role you sell to.</Small>
          )}
        </>
      ) : null}

      {locations.length ? (
        <>
          <SubHeading level={headingLevel}>Locations on the board</SubHeading>
          <ReadFrom host={host}>
            <ul style={{ ...LIST, display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
              {locations.map((place, i) => (
                <li key={`${i}-${place}`} style={{ minWidth: 0, maxWidth: "100%" }}>
                  <Pill tone="graphite" style={{ whiteSpace: "normal", overflowWrap: "anywhere" }}>
                    {place}
                  </Pill>
                </li>
              ))}
            </ul>
          </ReadFrom>
        </>
      ) : null}

      {withheld > 0 ? (
        <Small style={{ marginTop: "var(--space-3)" }}>
          {formatCount(withheld)} {withheld === 1 ? "title was" : "titles were"} left out because {withheld === 1 ? "it" : "they"} may name a person or a contact detail.
        </Small>
      ) : null}
    </Panel>
  );
}
