"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

import { Mark } from "../../../../components/Proof";

import { ExternalLink } from "../../ui";
import { QUOTE_FROM, sourceRefLabel } from "../copy.ts";
import { LABELS, alsoRead, cited, noticeText } from "../labels.ts";
import type { AnswerAst } from "../types.ts";
import { parseBody, type BodyBlock, type BodyInline } from "./inline.ts";
import { bounded, footerLine, judgeClaim, linkFor, sourceWords, type AnswerClaim, type AnswerSource, type Judged } from "./marks.ts";

const SANS: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5 };
const P: CSSProperties = { ...SANS, margin: "0 0 var(--space-2)", color: "var(--color-text)", overflowWrap: "anywhere" };
const NOTE: CSSProperties = { ...SANS, fontSize: "var(--text-note)", margin: "0 0 var(--space-2)", color: "var(--color-graphite)" };
const LIST: CSSProperties = { listStyle: "none", margin: "0 0 var(--space-3)", padding: 0, borderTop: "1px solid var(--color-hairline)" };
const ROW: CSSProperties = { ...SANS, fontSize: "var(--text-note)", padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-hairline)", overflowWrap: "anywhere" };
const VERDICT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-micro)", color: "var(--color-graphite)" };
const CHIP: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  justifyContent: "center",
  minWidth: 24,
  minHeight: 24,
  padding: "0 4px",
  margin: "0 1px",
  font: "inherit",
  fontSize: "var(--text-micro)",
  color: "var(--color-ink-2)",
  background: "transparent",
  border: "none",
  cursor: "pointer",
};
const QUOTE: CSSProperties = { ...SANS, fontSize: "var(--text-note)", margin: "var(--space-1) 0 0", padding: "0 0 0 var(--space-3)", borderLeft: "2px solid var(--color-divider)", color: "var(--color-ink-2)" };

/** First wins: a later source with an id already seen is dropped, so a repeated id can never swap a row or a link. */
function firstById(sources: readonly AnswerSource[]): AnswerSource[] {
  const seen = new Set<string>();
  return sources.filter((s) => {
    if (seen.has(s.id)) return false;
    seen.add(s.id);
    return true;
  });
}

/** English chrome inside an answer that may be in another language (WCAG 3.1.2). */
function En({ children }: { children: ReactNode }) {
  return <span lang="en">{children}</span>;
}

function Verdict({ children }: { children: ReactNode }) {
  return (
    <span data-agent-verdict lang="en" style={VERDICT}>
      {" "}
      {children}
    </span>
  );
}

function Inline({ nodes }: { nodes: readonly BodyInline[] }) {
  return (
    <>
      {nodes.map((n, i) => {
        switch (n.t) {
          case "text":
            return n.v;
          case "br":
            return <br key={i} />;
          case "strong":
            return (
              <strong key={i}>
                <Inline nodes={n.c} />
              </strong>
            );
          case "em":
            return (
              <em key={i}>
                <Inline nodes={n.c} />
              </em>
            );
          case "code":
            return (
              <code key={i} style={{ fontFamily: "var(--font-mono)", fontSize: "0.92em" }}>
                {n.v}
              </code>
            );
          default: {
            // TS-03: every node kind of the closed AST is drawn above; a new kind fails the typecheck here
            const unknownNode: never = n;
            return unknownNode;
          }
        }
      })}
    </>
  );
}

function Body({ blocks, lang }: { blocks: readonly BodyBlock[]; lang: string }) {
  return (
    <>
      {blocks.map((b, i) => {
        if (b.t === "code") {
          return (
            <pre key={i} lang={lang} style={{ ...P, fontFamily: "var(--font-mono)", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              <code>{b.v}</code>
            </pre>
          );
        }
        if (b.t === "list") {
          const List = b.ordered ? "ol" : "ul";
          return (
            <List key={i} style={{ ...P, paddingLeft: "1.25em" }}>
              {b.items.map((item, j) => (
                <li key={j}>
                  <Body blocks={item} lang={lang} />
                </li>
              ))}
            </List>
          );
        }
        return (
          <p key={i} lang={lang} style={P}>
            <Inline nodes={b.c} />
          </p>
        );
      })}
    </>
  );
}

function SourceRow({ source, n, id, quotes }: { source: AnswerSource; n: number; id: string; quotes: readonly string[] }) {
  const words = sourceWords(source);
  const href = linkFor(source);
  const name = source.title !== "" ? source.title : source.host;
  const date = source.fetched_at.slice(0, 10);
  return (
    <li id={id} tabIndex={-1} data-agent-source data-tier={source.tier} data-linked={href !== "" ? "yes" : "no"} style={ROW}>
      <span aria-hidden="true">[{n}] </span>
      {href !== "" ? (
        <ExternalLink href={href}>
          <bdi>{name}</bdi>
        </ExternalLink>
      ) : (
        <>
          <bdi>{name}</bdi>
          {source.host !== "" && source.host !== name ? (
            <>
              {" "}
              <bdi style={{ fontFamily: "var(--font-mono)", fontSize: "0.86em", color: "var(--color-graphite)" }}>{source.host}</bdi>
            </>
          ) : null}
        </>
      )}
      {source.publisher !== "" ? (
        <>
          {" "}
          <bdi style={{ color: "var(--color-graphite)" }}>{source.publisher}</bdi>
        </>
      ) : null}
      <div style={{ color: "var(--color-graphite)" }}>
        {words.tier !== "" ? <En>{words.tier}.</En> : null} {words.access !== "" ? <En>{words.access}.</En> : null}
        {date !== "" ? (
          <>
            {" "}
            {source.tier === "own" ? <En>{LABELS.reviewed} </En> : null}
            <time dateTime={date}>{date}</time>
          </>
        ) : null}
      </div>
      {quotes.map((q, i) => (
        <blockquote key={i} data-agent-quote style={QUOTE}>
          <En>{QUOTE_FROM}</En>
          <bdi>{source.host !== "" ? source.host : name}</bdi>: <bdi>{q}</bdi>
        </blockquote>
      ))}
    </li>
  );
}

type Quotes = ReadonlyMap<string, readonly string[]>;
type Row = { s: AnswerSource; n: number };

/** Every quote of the answer's claims, by the id of the source it quotes (an id once per claim). */
function quotesBySource(blocks: AnswerAst["blocks"]): Map<string, string[]> {
  const quotes = new Map<string, string[]>();
  for (const b of blocks) {
    for (const c of b.claims) {
      if (c.quote === undefined || c.quote === "") continue;
      for (const id of new Set(c.source_ids)) quotes.set(id, [...(quotes.get(id) ?? []), c.quote]);
    }
  }
  return quotes;
}

function SourceList({ kind, list, label, rowId, quotes }: { kind: "cited" | "other"; list: readonly Row[]; label: string; rowId(n: number): string; quotes: Quotes }) {
  return list.length === 0 ? null : (
    <section data-agent-sources={kind}>
      <p style={NOTE}>
        <En>{label}</En>
      </p>
      <ol aria-label={label} style={LIST}>
        {list.map(({ s, n }) => (
          <SourceRow key={s.id} source={s} n={n} id={rowId(n)} quotes={quotes.get(s.id) ?? []} />
        ))}
      </ol>
    </section>
  );
}

/** The cited sources, then the ones only read; each keeps its number in the answer's order (first one wins for an id). */
function SourceLists({ sources, rowId, quotes }: { sources: readonly AnswerSource[]; rowId(n: number): string; quotes: Quotes }) {
  const rows = sources.map((s, i) => ({ s, n: i + 1 }));
  const citedRows = rows.filter((r) => r.s.cited);
  const otherRows = rows.filter((r) => !r.s.cited);
  return (
    <>
      <SourceList kind="cited" list={citedRows} label={cited(citedRows.length)} rowId={rowId} quotes={quotes} />
      <SourceList kind="other" list={otherRows} label={alsoRead(otherRows.length)} rowId={rowId} quotes={quotes} />
    </>
  );
}

type ClaimProps = { claim: AnswerClaim; judged: Judged | undefined; lang: string; number: ReadonlyMap<string, number>; rowId(n: number): string };

/** One claim: its mark from the judged status, a chip per source of this answer (an id that is not one draws none), its verdict word. */
function ClaimSpan({ claim, judged: j, lang, number, rowId }: ClaimProps) {
  if (j === undefined || j.verdict === "unverified") return null;
  const text = <span lang={lang}>{claim.text}</span>;
  const chips = [...new Set(claim.source_ids)].flatMap((id) => {
    const n = number.get(id);
    return n === undefined
      ? []
      : [
          <button key={id} type="button" data-agent-ref aria-label={sourceRefLabel(n)} style={CHIP} onClick={() => document.getElementById(rowId(n))?.focus()}>
            [{n}]
          </button>,
        ];
  });
  return (
    <span data-agent-claim data-status={j.verdict}>
      {j.verdict === "checked" ? <Mark kind="check">{text}</Mark> : j.verdict === "inferred" ? <Mark kind="infer">{text}</Mark> : text}
      {chips}
      {j.verdict === "checked" ? <Verdict>{LABELS.checked}</Verdict> : j.verdict === "inferred" ? <Verdict>{LABELS.inferred}</Verdict> : null}{" "}
    </span>
  );
}

type BlockProps = { block: AnswerAst["blocks"][number]; parsed: ReturnType<typeof parseBody> | null; judged: readonly Judged[] } & Omit<ClaimProps, "claim" | "judged">;

/** A block with no claims is authored text (the closed body AST); otherwise a paragraph of claims. */
function AnswerBlock({ block, parsed, judged, lang, number, rowId }: BlockProps) {
  if (block.claims.length === 0) {
    return <div data-agent-block="authored">{parsed ? <Body blocks={parsed.blocks} lang={lang} /> : null}</div>;
  }
  return (
    <p data-agent-block="claims" style={P}>
      {block.claims.map((c, ci) => (
        <ClaimSpan key={ci} claim={c} judged={judged[ci]} lang={lang} number={number} rowId={rowId} />
      ))}
    </p>
  );
}

function Unverified({ claims, lang }: { claims: readonly AnswerClaim[]; lang: string }) {
  return (
    <section data-agent-unverified aria-label={LABELS.couldntVerify}>
      <p style={NOTE}>
        <En>{LABELS.couldntVerify}</En>
      </p>
      <ul style={{ ...LIST, borderTop: "none" }}>
        {claims.map((c, i) => (
          <li key={i} style={ROW}>
            <Mark kind="cut">
              <span lang={lang}>{c.text}</span>
            </Mark>
            <Verdict>{LABELS.cantVerify}</Verdict>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Suggestions({ items, lang }: { items: readonly string[]; lang: string }) {
  return (
    <section data-agent-suggestions>
      <p style={NOTE}>
        <En>{LABELS.suggestions}</En>
      </p>
      <ul style={{ ...LIST, borderTop: "none" }}>
        {items.map((s, i) => (
          <li key={i} lang={lang} style={ROW}>
            {s}
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * One answer, drawn from a closed AST. The status of every claim is the server's, narrowed by
 * `judgeClaim` (it only ever downgrades); nothing in a text ever draws a mark; links exist only for
 * sources, first one wins for a repeated id, and an id that is not a source draws nothing.
 */
export function Answer({ answer: raw }: { answer: AnswerAst }) {
  const uid = useId();
  const { answer, shortened: cut } = bounded(raw);
  const lang = answer.lang === "sv" ? "sv" : "en";
  const sources = firstById(answer.sources);
  const byId = new Map<string, AnswerSource>(sources.map((s) => [s.id, s]));
  const number = new Map<string, number>(sources.map((s, i) => [s.id, i + 1]));
  const rowId = (n: number) => `${uid}-source-${n}`;

  const judged = answer.blocks.map((b) => b.claims.map((c) => judgeClaim(c, byId)));
  const authored = answer.blocks.map((b) => (b.claims.length === 0 ? parseBody(b.text) : null));
  const shortened = cut || authored.some((p) => p !== null && p.shortened);
  const unverified = answer.blocks.flatMap((b, bi) => b.claims.filter((_, ci) => judged[bi]?.[ci]?.verdict === "unverified"));
  const line = footerLine(judged.flat());

  return (
    <div data-agent-answer style={{ minWidth: 0, overflowWrap: "anywhere" }}>
      {answer.blocks.map((b, bi) => (
        <AnswerBlock key={bi} block={b} parsed={authored[bi] ?? null} judged={judged[bi] ?? []} lang={lang} number={number} rowId={rowId} />
      ))}
      {answer.notices.map((code, i) => {
        const text = noticeText(code);
        return text === "" ? null : (
          <p key={i} data-agent-notice style={NOTE}>
            <En>{text}</En>
          </p>
        );
      })}
      {line !== "" ? (
        <p data-agent-checkedline style={NOTE}>
          <En>{line}</En>
        </p>
      ) : null}
      {unverified.length > 0 ? <Unverified claims={unverified} lang={lang} /> : null}
      <SourceLists sources={sources} rowId={rowId} quotes={quotesBySource(answer.blocks)} />
      {answer.suggestions.length > 0 ? <Suggestions items={answer.suggestions} lang={lang} /> : null}
      {shortened ? (
        <p data-agent-shortened style={NOTE}>
          <En>{LABELS.shortened}</En>
        </p>
      ) : null}
    </div>
  );
}
