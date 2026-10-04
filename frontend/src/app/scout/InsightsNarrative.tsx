import type { CSSProperties, ReactNode } from "react";

import { Endnotes, Galley, type Note as ProofNote } from "@/components/Proof";

import {
  CLAIM_TEXT,
  Checked,
  FramedText,
  LABEL,
  LIST,
  QuoteFrame,
  ReadFrom,
  SUPPORT,
  checkedSource,
  evidenceNote,
  items,
  lines,
  noteBook,
  proofing,
  roleName,
  roleSentence,
  roleToReach,
  text,
  type NoteDraft,
} from "./LeadDossier";
import type {
  BuyingRole,
  Competitor,
  FieldStatus,
  GoalSpec,
  GtmStrategy,
  PlanStep,
  ProductModel,
  Relation,
  Segment,
  ValueProp,
} from "./types";
import { domainOf } from "./ui";

/**
 * What the scout understood about the seller, as a galley built ONLY from the fields the model,
 * the goal and the playbook actually carry: what is sold, to whom and where; what the site
 * promises; the role to reach; the competitors named; the kinds of companies to look for. A field
 * the run did not produce is left out, never filled.
 *
 * All of it is the scout's reading of somebody's website, so it sits in the labelled "Read from"
 * frame (ledger Ruling 34), marked by how it stands: the blue pencil where the model says the site
 * states it AND a page the scout read backs it (the margin gives the page and the date), graphite
 * where it was inferred, nothing where it is stated but unsourced.
 *
 * No "use client": no state.
 */

/** The mark a model field earns: checked, inferred, or none (stated without a page to show). */
function fieldNote(status: FieldStatus | undefined, evidence: unknown): NoteDraft | null {
  if (status === "inferred") return { kind: "infer", verdict: "Inferred.", src: "Not stated in so many words on a page the scout read." };
  if (status === "stated" && checkedSource(evidence)) return evidenceNote(evidence);
  return null;
}

/** "a", "a and b", "a, b and c". */
function listed(words: string[]): string {
  if (words.length <= 1) return words[0] ?? "";
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

const RELATION: Record<Relation, string> = {
  decision_maker: "decides",
  influencer: "influences the choice",
  blocker: "can stop it",
  sponsor: "backs it",
  other: "",
};

const HEADLINE: CSSProperties = {
  fontFamily: "var(--font-serif)",
  fontSize: "clamp(21px, 2vw, 27px)",
  fontWeight: 500,
  lineHeight: 1.35,
  color: "var(--color-text)",
  margin: 0,
  textWrap: "balance",
  overflowWrap: "anywhere",
};

const SUB: CSSProperties = { ...LABEL, marginTop: "var(--space-6)" };

const RULED_ITEM: CSSProperties = { padding: "var(--space-3) 0", borderBottom: "1px solid var(--color-hairline)", minWidth: 0 };

/** A claim that carries its mark when it has one, and reads plainly when it does not. */
function Marked({ note, children }: { note: ProofNote | null; children: ReactNode }) {
  return note ? <Checked note={note}>{children}</Checked> : <>{children}</>;
}

export function InsightsNarrative({
  model,
  goal,
  strategy,
  website,
  still,
}: {
  model: ProductModel;
  goal: GoalSpec | null;
  strategy: GtmStrategy | null;
  /** The address the visitor typed: the frame's label when the model does not name the seller's domain. */
  website: string;
  /** The run has ended: the marks are simply there, drawn and still (DESIGN.md "The live scout"). */
  still: boolean;
}) {
  const book = noteBook();
  const add = (draft: NoteDraft | null) => (draft ? book.add(draft) : null);
  const host = domainOf(text(model.seller_domain) || website);

  const offer = text(model.offer?.value);
  const sectors = lines(model.icp?.sectors);
  const goalPlaces = lines(goal?.geographies);
  const places = goalPlaces.length ? goalPlaces : lines(model.icp?.geographies);
  const promises = items<ValueProp>(model.value_props).filter((v) => text(v.claim) && v.status !== "unknown");
  // the role the sentence names, then every other named role once (by identity: two may share a title)
  const first = roleToReach(goal);
  const others = items<BuyingRole>(goal?.persona).filter((r) => r !== first && roleName(r));
  const competitors = competitorsOf(model, goal);
  const segments = items<Segment>(strategy?.segments).filter((s) => text(s.name));
  const steps = items<PlanStep>(strategy?.plan_30_60_90);
  const summary = text(strategy?.summary);

  // notes are numbered in reading order, so each is added where its claim is set
  const offerNote = offer ? add(fieldNote(model.offer.status, model.offer.evidence)) : null;
  const sectorNote = sectors.length && model.icp?.status === "inferred" ? add(fieldNote("inferred", [])) : null;

  return (
    <Galley {...proofing(still)}>
      <ReadFrom host={host} style={{ marginTop: 0 }}>
        {offer ? (
          <p style={HEADLINE}>
            You sell <Marked note={offerNote}>{offer}</Marked>
            {sectors.length ? (
              <>
                {" "}
                to <Marked note={sectorNote}>{listed(sectors)}</Marked>
              </>
            ) : null}
            {places.length ? ` in ${listed(places)}` : null}.
          </p>
        ) : null}

        {promises.length ? (
          <>
            <h3 style={SUB}>What your site promises</h3>
            <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
              {promises.map((promise, i) => (
                <li key={`${i}-${promise.claim}`} style={RULED_ITEM}>
                  <p style={CLAIM_TEXT}>
                    <Marked note={add(fieldNote(promise.status, promise.evidence))}>{text(promise.claim)}</Marked>
                  </p>
                  {text(promise.proof) ? <p style={{ ...SUPPORT, marginTop: 3 }}>{text(promise.proof)}</p> : null}
                </li>
              ))}
            </ul>
          </>
        ) : null}

        <h3 style={SUB}>Who buys</h3>
        <p style={CLAIM_TEXT}>{roleSentence(goal)}</p>
        {others.length ? (
          <ul style={{ ...LIST, marginTop: "var(--space-2)", borderTop: "1px solid var(--color-divider)" }}>
            {others.map((role, i) => (
              <RoleLine key={`${i}-${roleName(role)}`} role={role} note={role.status === "inferred" ? add(fieldNote("inferred", [])) : null} />
            ))}
          </ul>
        ) : null}

        {competitors.length ? (
          <>
            <h3 style={SUB}>Competitors named</h3>
            <ul style={{ ...LIST, borderTop: "1px solid var(--color-divider)" }}>
              {competitors.map((competitor, i) => (
                <li key={`${i}-${competitor.name}`} style={RULED_ITEM}>
                  <p style={CLAIM_TEXT}>
                    <Marked note={competitor.status === "inferred" ? add(fieldNote("inferred", [])) : null}>
                      <span style={{ fontWeight: 600 }}>{competitor.name}</span>
                    </Marked>
                  </p>
                  {text(competitor.angle) ? <p style={{ ...SUPPORT, marginTop: 3 }}>{text(competitor.angle)}</p> : null}
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </ReadFrom>

      {segments.length ? (
        <QuoteFrame label="Worked out from your site and the market pages the scout read" style={{ marginTop: "var(--space-8)" }}>
          <h3 style={{ ...LABEL, marginTop: "var(--space-1)" }}>The kinds of companies to look for</h3>
          {summary ? <FramedText>{summary}</FramedText> : null}
          <ol style={{ ...LIST, marginTop: "var(--space-3)", borderTop: "1px solid var(--color-divider)" }}>
            {segments.map((segment, i) => {
              const move = firstMove(segment, steps);
              const why = text(segment.rationale);
              return (
                <li key={`${i}-${segment.id}`} style={RULED_ITEM}>
                  <p style={{ ...CLAIM_TEXT, fontWeight: 600 }}>{text(segment.name)}</p>
                  {why ? (
                    <p style={{ ...CLAIM_TEXT, color: "var(--color-ink-2)", marginTop: 3 }}>
                      <Marked note={add(fieldNote(segment.status, segment.evidence))}>{why}</Marked>
                    </p>
                  ) : null}
                  {move ? (
                    <p style={{ ...SUPPORT, color: "var(--color-text)", marginTop: "var(--space-2)" }}>
                      <span style={{ fontWeight: 650 }}>First move:</span> {move}
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </QuoteFrame>
      ) : null}

      {book.notes.length ? <Endnotes notes={book.notes} label="The checker's notes on what the scout understood" /> : null}
    </Galley>
  );
}

function RoleLine({ role, note }: { role: BuyingRole; note: ProofNote | null }) {
  const name = roleName(role);
  const relation = Object.hasOwn(RELATION, role.relation) ? RELATION[role.relation] : "";
  const others = lines(role.titles).filter((t) => t !== name);
  return (
    <li style={RULED_ITEM}>
      <p style={CLAIM_TEXT}>
        <Marked note={note}>{name}</Marked>
        {relation ? <span style={{ ...SUPPORT, display: "inline" }}>, {relation}</span> : null}
      </p>
      {others.length ? <p style={{ ...SUPPORT, marginTop: 3 }}>Also titled {listed(others)}.</p> : null}
    </li>
  );
}

/** The competitors the model read and the ones the goal carries, once each (by name, any case). */
function competitorsOf(model: ProductModel, goal: GoalSpec | null): Competitor[] {
  const seen = new Set<string>();
  const out: Competitor[] = [];
  const push = (competitor: Competitor) => {
    const key = competitor.name.toLowerCase();
    if (!competitor.name || seen.has(key)) return;
    seen.add(key);
    out.push(competitor);
  };
  for (const c of items<Competitor>(model.competitors)) push({ ...c, name: text(c.name), angle: text(c.angle) });
  for (const name of lines(goal?.competitors)) push({ name, angle: "", status: "stated" });
  return out;
}

/** The playbook's earliest step for this segment (its 30-day move, else the next one it has). */
function firstMove(segment: Segment, steps: PlanStep[]): string {
  const own = steps.filter((step) => step.segment_id === segment.id && text(step.action)).sort((a, b) => a.day - b.day);
  return own.length ? text(own[0].action) : "";
}
