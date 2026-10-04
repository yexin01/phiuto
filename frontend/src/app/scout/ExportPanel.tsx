"use client";

import { useEffect, useId, useRef, useState, type CSSProperties } from "react";

import { deleteRun, exportUrl, hasDeleteToken } from "./engineClient";
import { RETENTION_DAYS } from "./live";
import { DELETION_NOTE, type ExportFormat, type ScoutId } from "./types";
import { VISUALLY_HIDDEN, buttonClass, plural } from "./ui";

/**
 * Taking the scout away, and ending it. Three downloads, each a plain link that opens in a new
 * tab: across origins a browser ignores `download`, and the engine's `Content-Disposition:
 * attachment` is what makes each one a file (F1b peer finding 6). The share-link sentence. And
 * deleting: offered only in the browser that started the scout, the one holding its delete token
 * (ledger Ruling 16, revised); every other browser reads who can delete it and when it goes anyway.
 *
 * After a delete (or the one 404, which also means it is gone) `onDeleted` hands over to the run
 * screen, which forgets the scout and says it was deleted.
 */

const EXPORTS: readonly { fmt: ExportFormat; label: string }[] = [
  { fmt: "json", label: "Data (JSON)" },
  { fmt: "csv", label: "Spreadsheet (CSV)" },
  { fmt: "html", label: "Report (HTML)" },
];

type Step = "idle" | "confirm" | "deleting" | "busy" | "failed" | "lost";

const H2: CSSProperties = { fontSize: "var(--text-h3)", fontWeight: 520, lineHeight: 1.18, margin: "0 0 var(--space-4)" };
const NOTE: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-note)", lineHeight: 1.45, color: "var(--color-graphite)", margin: 0 };
const UI_TEXT: CSSProperties = { fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5, color: "var(--color-text)", margin: 0 };

export function ExportPanel({ id, finished, onDeleted }: { id: ScoutId; finished: boolean; onDeleted: () => void }) {
  const headingId = useId();
  const [step, setStep] = useState<Step>("idle");
  // read on every render: `deleteRun` and a 404 forget the token, and the control must follow
  const owner = hasDeleteToken(id) && step !== "lost";
  const links = EXPORTS.flatMap(({ fmt, label }) => {
    const href = exportUrl(id, fmt);
    return href ? [{ fmt, label, href }] : [];
  });

  // the button that was pressed goes away with its step: focus moves to what replaces it
  const startButton = useRef<HTMLButtonElement>(null);
  const confirmButton = useRef<HTMLButtonElement>(null);
  const lostNote = useRef<HTMLParagraphElement>(null);
  const focusNext = useRef<"start" | "confirm" | "lost" | null>(null);
  useEffect(() => {
    const target = focusNext.current;
    focusNext.current = null;
    if (target === "confirm") confirmButton.current?.focus();
    else if (target === "start") startButton.current?.focus();
    else if (target === "lost") lostNote.current?.focus();
  }, [step]);

  const go = (next: Step, focus: "start" | "confirm" | "lost" | null = null) => {
    focusNext.current = focus;
    setStep(next);
  };

  const remove = async () => {
    go("deleting");
    const res = await deleteRun(id);
    // deleted, or already gone (the one 404 says both): nothing is left to show
    if (res.ok || (res.status === 404 && res.code !== "not_public")) onDeleted();
    // the token vanished from this browser (cleared storage, another tab): say who can delete now
    else if (res.code === "no_delete_token") go("lost", "lost");
    else go(res.status === 429 ? "busy" : "failed", "start");
  };

  const confirming = step === "confirm" || step === "deleting";
  return (
    <section className="sheet" aria-labelledby={headingId} style={{ padding: "clamp(16px, 3vw, 32px)", minWidth: 0 }}>
      <h2 id={headingId} style={H2}>
        Take it with you
      </h2>

      {finished && links.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-3)" }}>
          {links.map(({ fmt, label, href }) => (
            <a key={fmt} href={href} target="_blank" rel="noopener noreferrer" className={buttonClass("outline")}>
              {label}
              <span style={VISUALLY_HIDDEN}> (opens in a new tab)</span>
            </a>
          ))}
        </div>
      ) : (
        <p style={NOTE}>{links.length ? "The downloads are ready when the scout has finished." : "Downloads aren't available here."}</p>
      )}

      <p style={{ ...UI_TEXT, maxWidth: "62ch", marginTop: "var(--space-4)" }}>
        Anyone with this link can open this scout until it is deleted or expires.
      </p>

      <div style={{ marginTop: "var(--space-6)", paddingTop: "var(--space-4)", borderTop: "1px solid var(--color-hairline)" }}>
        {owner ? (
          <div style={{ display: "grid", gap: "var(--space-3)", justifyItems: "start" }}>
            <p style={{ ...UI_TEXT, maxWidth: "62ch" }}>
              {confirming
                ? "Delete it for everyone who has the link? This can't be undone."
                : `You started this scout in this browser, so you can delete it here. Otherwise it is removed automatically after ${plural(RETENTION_DAYS, "day")}.`}
            </p>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-3)" }}>
              {confirming ? (
                <>
                  <button ref={confirmButton} type="button" className={buttonClass("outline")} disabled={step === "deleting"} onClick={remove}>
                    {step === "deleting" ? "Deleting…" : "Delete it"}
                  </button>
                  <button type="button" className={buttonClass("quiet")} disabled={step === "deleting"} onClick={() => go("idle", "start")}>
                    Keep it
                  </button>
                </>
              ) : (
                <button ref={startButton} type="button" className={buttonClass("quiet")} onClick={() => go("confirm", "confirm")}>
                  Delete this scout
                </button>
              )}
            </div>
            <p role="status" style={NOTE}>
              {step === "busy"
                ? "Too many tries from this connection. Try again in a minute."
                : step === "failed"
                  ? "We couldn't delete it just now. Try again in a moment."
                  : ""}
            </p>
          </div>
        ) : (
          <p ref={lostNote} tabIndex={-1} style={{ ...NOTE, maxWidth: "62ch" }}>
            {DELETION_NOTE}
          </p>
        )}
      </div>
    </section>
  );
}
