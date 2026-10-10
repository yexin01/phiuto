"use client";

import { useEffect, useId, useMemo, useState, type CSSProperties } from "react";

import { Mark, Ref, type MarkKind } from "@/components/Proof";

import { CHANNELS, draftFor, type Channel, type Lead } from "./data";
import { SliderField } from "./ui";

/**
 * Pick a lead, pick a channel, and read a first-touch draft written from that
 * lead's own evidence. The draft is set as a proof on paper: every fact it
 * cites from the lead is marked the way the lead's proof marks it, and the
 * checker's notes under the letter say where each came from. Nothing here
 * sends anything.
 */

const SANS = "var(--font-sans)";
const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

const VERDICT: Record<MarkKind, string> = {
  signal: "Reason to call.",
  check: "Checked.",
  infer: "Inferred.",
  cut: "Can't verify.",
};

/** A fact the draft may cite, and the ways it can appear in the text. */
type Cite = { key: string; kind: MarkKind; needles: string[]; src: string; when?: string | undefined };
type Run = { text: string; mark?: { kind: MarkKind; n: number } | undefined };
type Block =
  | { t: "para"; lines: Run[][] }
  | { t: "heading"; text: string }
  | { t: "step"; day: string; runs: Run[] }
  | { t: "sign"; text: string };
type Parsed = { subject: Run[] | null; blocks: Block[]; notes: { n: number; cite: Cite }[] };

function cap(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function citesFor(lead: Lead): Cite[] {
  const sig = lead.top.text.replace(/^./, (c) => c.toLowerCase());
  const economic = lead.org[2];
  const cites: Cite[] = [
    {
      key: "signal",
      kind: "signal",
      // Longest first: the call script and the intro quote a shortened signal.
      needles: [sig, sig.slice(0, 70), sig.slice(0, 60)],
      src: `${lead.top.type} signal, ${lead.top.source}.`,
      when: `${cap(lead.top.ago)}, ${lead.top.date}`,
    },
    { key: "deal", kind: "infer", needles: [lead.deal], src: lead.dealBasis },
    {
      key: "role",
      kind: lead.contactConf === "High" ? "check" : "infer",
      needles: [`${lead.contactRole} at ${lead.company}`],
      src: `${lead.contactSource.replace(/ \+ /g, " and ")}.`,
      when: `${lead.contactConf} confidence`,
    },
  ];
  if (economic) {
    cites.push({ key: "economic", kind: "infer", needles: [economic.name], src: `${economic.role}, ${economic.note}.` });
  }
  return cites;
}

/** Splits one line into runs, marking the first appearance of each cited fact. */
function markRuns(text: string, cites: Cite[], used: Map<string, number>, next: () => number): Run[] {
  const runs: Run[] = [];
  let rest = text;
  for (;;) {
    let best: { cite: Cite; at: number; len: number } | null = null;
    for (const c of cites) {
      if (used.has(c.key)) continue;
      for (const needle of c.needles) {
        if (!needle) continue;
        const at = rest.indexOf(needle);
        if (at >= 0) {
          if (!best || at < best.at) best = { cite: c, at, len: needle.length };
          break;
        }
      }
    }
    if (!best) {
      if (rest) runs.push({ text: rest });
      return runs;
    }
    if (best.at > 0) runs.push({ text: rest.slice(0, best.at) });
    const n = next();
    used.set(best.cite.key, n);
    runs.push({ text: rest.slice(best.at, best.at + best.len), mark: { kind: best.cite.kind, n } });
    rest = rest.slice(best.at + best.len);
  }
}

const STEP = /^(?:DAY|Day) (\d+)(?: · |: )(.*)$/;
const SIGN = /^(?:— )?Sent from /;

/** "OPENER (15s)" to "Opener (15s)": the script's shouted labels, in sentence case. */
function sentenceCase(s: string): string {
  return s.replace(/^[A-Z][A-Z ]*[A-Z]\b/, (m) => m.charAt(0) + m.slice(1).toLowerCase());
}

/**
 * Reads the plain-text draft into the parts a letter is set in: subject,
 * paragraphs, the call script's headings, the sequence's days and the
 * signature. Glyph arrows and middle dots become words.
 */
function parseDraft(draft: string, channel: Channel, cites: Cite[]): Parsed {
  const used = new Map<string, number>();
  let count = 0;
  const next = () => ++count;
  const mark = (t: string) => markRuns(t, cites, used, next);

  const chunks = draft.trimEnd().split("\n\n");
  let subject: Run[] | null = null;
  const first = chunks[0] ?? "";
  if (first.startsWith("Subject: ")) {
    const [subjectLine = "", ...restLines] = first.split("\n");
    subject = mark(subjectLine.slice("Subject: ".length));
    chunks[0] = restLines.join("\n");
  }

  const blocks: Block[] = [];
  for (const chunk of chunks) {
    if (!chunk) continue;
    const lines = chunk.split("\n");
    // "Day 4: LinkedIn message, one line…" (older drafts: "DAY 4 · LinkedIn DM — one line…").
    if (channel === "sequence" && lines.every((l) => STEP.test(l))) {
      for (const line of lines) {
        const m = STEP.exec(line);
        if (!m) continue;
        const text = (m[2] ?? "").replace(" — ", ": ");
        blocks.push({ t: "step", day: `Day ${m[1]}`, runs: mark(cap(text)) });
      }
      continue;
    }
    // The signature line, with or without a leading dash.
    if (SIGN.test(chunk)) {
      blocks.push({ t: "sign", text: chunk.replace(/^— /, "").replace(/ · /g, ", ") });
      continue;
    }
    if (channel === "call") {
      const [head = "", ...body] = lines;
      blocks.push({ t: "heading", text: sentenceCase(head) });
      const said = body.map((l) => l.replace(/\s*→\s*(\w)/g, (_m, c: string) => ` ${c.toUpperCase()}`));
      if (said.length) blocks.push({ t: "para", lines: said.map(mark) });
      continue;
    }
    if (channel === "sequence") {
      blocks.push({ t: "sign", text: chunk });
      continue;
    }
    blocks.push({ t: "para", lines: lines.map(mark) });
  }

  const notes = cites
    .filter((c) => used.has(c.key))
    .map((cite) => ({ n: used.get(cite.key) as number, cite }))
    .sort((a, b) => a.n - b.n);
  return { subject, blocks, notes };
}

function Runs({ runs }: { runs: Run[] }) {
  return (
    <>
      {runs.map((r, i) =>
        r.mark ? (
          <span key={i}>
            <Mark kind={r.mark.kind} delay={180 + (r.mark.n - 1) * 220}>
              {r.text}
            </Mark>
            <Ref n={r.mark.n} kind={r.mark.kind} />
          </span>
        ) : (
          <span key={i}>{r.text}</span>
        ),
      )}
    </>
  );
}

export function OutreachPanel({ leads, initialLeadId }: { leads: Lead[]; initialLeadId: string }) {
  const named = useMemo(() => leads.filter((l) => l.namedContact), [leads]);
  const [leadId, setLeadId] = useState(initialLeadId);
  const [channel, setChannel] = useState<Channel>("email");
  const [warmth, setWarmth] = useState(70);
  const [sigLine, setSigLine] = useState(true);
  const uid = useId();

  // A second "Draft outreach" from the leads above hands a new lead in: follow it.
  useEffect(() => {
    setLeadId(initialLeadId);
  }, [initialLeadId]);

  // Only a named person gets a letter; a company-only lead never drafts as "Hi Company,".
  const lead = named.find((l) => l.id === leadId) ?? named[0];
  const parsed = useMemo(
    () => (lead ? parseDraft(draftFor(lead, channel, warmth, sigLine), channel, citesFor(lead)) : null),
    [lead, channel, warmth, sigLine],
  );

  if (!lead || !parsed) {
    return (
      <p className="hint" style={{ margin: 0 }}>
        No lead in this run has a named person to write to.
      </p>
    );
  }

  const picks = named.slice(0, 10);
  if (!picks.some((l) => l.id === lead.id)) picks.push(lead);
  const channelLabel = CHANNELS.find((c) => c.key === channel)?.label ?? "";
  const tone = warmth > 60 ? "Warm" : warmth > 30 ? "Even" : "Direct";
  const pad = "clamp(20px, 3vw, 44px)";

  return (
    <div
      data-cols
      style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.55fr)", gap: "clamp(24px, 3.5vw, 48px)", alignItems: "start" }}
    >
      {/* The controls: the interface voice. */}
      <div style={{ display: "flex", flexDirection: "column", gap: 28, minWidth: 0 }}>
        <div role="group" aria-labelledby={`${uid}-lead`}>
          <span id={`${uid}-lead`} className="label" style={{ marginBottom: 10 }}>
            Drafting for
          </span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {picks.map((l) => (
              <button key={l.id} type="button" className="chip" aria-pressed={l.id === lead.id} onClick={() => setLeadId(l.id)}>
                {l.company}
              </button>
            ))}
          </div>
        </div>

        <div role="group" aria-labelledby={`${uid}-channel`}>
          <span id={`${uid}-channel`} className="label" style={{ marginBottom: 10 }}>
            Channel
          </span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {CHANNELS.map((c) => (
              <button key={c.key} type="button" className="chip" aria-pressed={channel === c.key} onClick={() => setChannel(c.key)}>
                {c.label}
              </button>
            ))}
          </div>
        </div>

        {channel === "email" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 18, paddingTop: 22, borderTop: HAIR }}>
            <div>
              <label className="label" htmlFor={`${uid}-tone`} style={{ marginBottom: 0 }}>
                Tone
              </label>
              <SliderField
                id={`${uid}-tone`}
                value={warmth}
                onChange={setWarmth}
                lo="Straight to the point"
                hi="Warm and contextual"
                valueLabel={tone}
              />
            </div>
            <label style={{ display: "flex", alignItems: "flex-start", gap: 10, fontSize: 14.5, lineHeight: 1.45, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={sigLine}
                onChange={(e) => setSigLine(e.target.checked)}
                style={{ width: 18, height: 18, margin: "1px 0 0", flex: "none" }}
              />
              Include the &ldquo;reply tracking on&rdquo; signature line
            </label>
          </div>
        )}

        <p className="hint" style={{ margin: 0, paddingTop: 18, borderTop: HAIR }}>
          Drafted from this lead&#39;s own evidence, not a template. Nothing sends from this screen; this is a demo.
        </p>
      </div>

      {/* The letter: a proof on paper, on the board. */}
      <div className="board" style={{ padding: "clamp(10px, 2.2vw, 28px)", minWidth: 0 }}>
        <article
          key={`${lead.id}-${channel}`}
          className="sheet"
          data-proof="scroll"
          aria-label={`${channelLabel} draft for ${lead.contactName}`}
          style={{ minWidth: 0 }}
        >
          <dl
            style={{
              margin: 0,
              padding: `20px ${pad} 16px`,
              borderBottom: RULE,
              display: "grid",
              gridTemplateColumns: "4.8rem minmax(0, 1fr)",
              gap: "7px 14px",
              alignItems: "baseline",
              fontSize: 14,
            }}
          >
            <dt style={{ fontSize: 12.5, fontWeight: 650, color: "var(--color-graphite)" }}>To</dt>
            <dd style={{ margin: 0, minWidth: 0 }}>
              <span style={{ fontWeight: 650 }}>{lead.contactName}</span>
              <span style={{ color: "var(--color-ink-2)" }}>
                , {lead.contactRole}, {lead.company}
              </span>
            </dd>
            <dt style={{ fontSize: 12.5, fontWeight: 650, color: "var(--color-graphite)" }}>Channel</dt>
            <dd style={{ margin: 0, color: "var(--color-ink-2)" }}>{channelLabel}</dd>
            {parsed.subject ? (
              <>
                <dt style={{ fontSize: 12.5, fontWeight: 650, color: "var(--color-graphite)" }}>Subject</dt>
                <dd style={{ margin: 0, minWidth: 0, fontFamily: SERIF, fontSize: 17, fontWeight: 500, lineHeight: 1.4 }}>
                  <Runs runs={parsed.subject} />
                </dd>
              </>
            ) : null}
          </dl>

          <div style={{ padding: `26px ${pad} 8px`, fontFamily: SERIF, fontSize: 17, lineHeight: 1.62, overflowWrap: "anywhere" }}>
            {parsed.blocks.map((b, i) => {
              if (b.t === "heading") {
                return (
                  <h3
                    key={i}
                    style={{
                      fontFamily: SANS,
                      fontSize: 13.5,
                      fontWeight: 650,
                      letterSpacing: 0,
                      color: "var(--color-ink-2)",
                      margin: i === 0 ? "0 0 4px" : "22px 0 4px",
                    }}
                  >
                    {b.text}
                  </h3>
                );
              }
              if (b.t === "step") {
                return (
                  <p
                    key={i}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "4.4rem minmax(0, 1fr)",
                      gap: 12,
                      alignItems: "baseline",
                      margin: 0,
                      padding: "9px 0",
                      borderTop: i === 0 ? 0 : HAIR,
                    }}
                  >
                    <span style={{ fontFamily: SANS, fontSize: 13, fontWeight: 650, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>
                      {b.day}
                    </span>
                    <span>
                      <Runs runs={b.runs} />
                    </span>
                  </p>
                );
              }
              if (b.t === "sign") {
                return (
                  <p key={i} style={{ fontFamily: SANS, fontSize: 13.5, lineHeight: 1.5, color: "var(--color-graphite)", margin: "18px 0 18px" }}>
                    {b.text}
                  </p>
                );
              }
              return (
                <p key={i} style={{ margin: "0 0 1em", maxWidth: "64ch" }}>
                  {b.lines.map((line, j) => (
                    <span key={j}>
                      {j > 0 ? <br /> : null}
                      <Runs runs={line} />
                    </span>
                  ))}
                </p>
              );
            })}
          </div>

          {parsed.notes.length > 0 && (
            <div style={{ padding: `16px ${pad} ${pad}`, borderTop: HAIR }}>
              <h3 style={{ fontFamily: SANS, fontSize: 12.5, fontWeight: 650, letterSpacing: 0, color: "var(--color-graphite)", margin: "0 0 10px" }}>
                What this draft cites
              </h3>
              <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 10 }}>
                {parsed.notes.map(({ n, cite }) => (
                  <li
                    key={cite.key}
                    className="note mk-note"
                    data-kind={cite.kind}
                    style={
                      {
                        display: "grid",
                        gridTemplateColumns: "1.7em minmax(0, 1fr)",
                        ["--mk-delay" as string]: `${420 + (n - 1) * 220}ms`,
                      } as CSSProperties
                    }
                  >
                    <span className="note-n">{n}</span>
                    <span>
                      <span className="note-verdict">{VERDICT[cite.kind]}</span>
                      <span className="note-src"> {cite.src}</span>
                      {cite.when ? (
                        <span className="note-when" style={{ display: "block" }}>
                          {cite.when}
                        </span>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </article>
      </div>
    </div>
  );
}
