"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import styles from "./WaitlistForm.module.css";

const ACCENT = "#ec3013";

/** Inline overrides the prototype puts on top of `.input`: taller, larger,
 *  and lifted off the panel's #eae9e9 ground onto the page ground. */
const INPUT: CSSProperties = { minHeight: 46, fontSize: 15, background: "#f3f2f2" };
const LABEL: CSSProperties = { fontSize: 13 };

/**
 * The design-partner application. One piece of state in the prototype —
 * `sent` — swaps the whole panel for its confirmation.
 */
export function WaitlistForm() {
  const [sent, setSent] = useState(false);
  const confirmation = useRef<HTMLDivElement>(null);

  // Swapping the form for the confirmation is a silent change to anyone not
  // watching the screen, and it drops focus to <body>. Announce it and move
  // focus onto it.
  useEffect(() => {
    if (sent) confirmation.current?.focus();
  }, [sent]);
  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [problem, setProblem] = useState("");

  if (sent) {
    return (
      <div
        ref={confirmation}
        role="status"
        aria-live="polite"
        tabIndex={-1}
        style={{
          border: `2px solid ${ACCENT}`,
          background: "#fff2ef",
          padding: "clamp(24px,4vw,40px)",
        }}
      >
        <div style={{ fontSize: 28, fontWeight: 800, margin: "0 0 12px" }}>Thank you.</div>
        <p style={{ fontSize: 17, lineHeight: 1.55, color: "rgba(32,30,29,0.8)", margin: 0 }}>
          We read every application. If your problem fits the wedge — recurring, expensive, and
          verification genuinely matters — we&apos;ll reply within a few days to scope one goal
          together.
        </p>
      </div>
    );
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        // TODO: POST { name, company, email, problem } to the Python API once the
        // design-partner endpoint exists. Nothing leaves the browser today.
        setSent(true);
      }}
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 20,
        border: "2px solid #201e1d",
        padding: "clamp(24px,4vw,40px)",
        background: "#eae9e9",
      }}
    >
      <div className={styles.field}>
        <label htmlFor="wl-name" style={LABEL}>
          Name
        </label>
        <input
          id="wl-name"
          name="name"
          autoComplete="name"
          className={styles.input}
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          style={INPUT}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor="wl-company" style={LABEL}>
          Company
        </label>
        <input
          id="wl-company"
          name="company"
          autoComplete="organization"
          className={styles.input}
          required
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          style={INPUT}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor="wl-email" style={LABEL}>
          Work email
        </label>
        <input
          id="wl-email"
          name="email"
          autoComplete="email"
          type="email"
          className={styles.input}
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          style={INPUT}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor="wl-problem" style={LABEL}>
          Your recurring data problem
        </label>
        <textarea
          id="wl-problem"
          name="problem"
          className={styles.input}
          required
          placeholder="e.g. We re-qualify ~80 suppliers every quarter across certifications, financials and delivery capacity."
          value={problem}
          onChange={(e) => setProblem(e.target.value)}
          style={{ minHeight: 130, fontSize: 15, background: "#f3f2f2" }}
        />
      </div>
      <button
        type="submit"
        className="btn btn-accent"
        style={{ alignSelf: "flex-start", border: "none", fontSize: 16, padding: "14px 26px" }}
      >
        Apply as a design partner
      </button>
      <span style={{ fontSize: 13, color: "rgba(32,30,29,0.5)" }}>
        Prototype form — not wired to a backend yet.
      </span>
    </form>
  );
}
