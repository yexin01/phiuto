"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { CONTACT_EMAIL } from "@/lib/site";
import styles from "./WaitlistForm.module.css";

const ACCENT = "#ec3013";

/** Inline overrides the prototype puts on top of `.input`: taller, larger,
 *  and lifted off the panel's #eae9e9 ground onto the page ground. */
const INPUT: CSSProperties = { minHeight: 46, fontSize: 15, background: "#f3f2f2" };
const LABEL: CSSProperties = { fontSize: 13 };

/** Keeps the honeypot off-screen without `display:none`, which bots check for. */
const OFFSCREEN: CSSProperties = {
  position: "absolute",
  left: -9999,
  top: 0,
  width: 1,
  height: 1,
  overflow: "hidden",
};

type Status = "idle" | "submitting" | "ok" | "error";

/**
 * The design-partner application.
 *
 * The one rule that matters: `status` reaches "ok" only on a 2xx from
 * /api/waitlist. The previous version set it unconditionally, so every applicant
 * was shown "Thank you, we'll reply within a few days" while their application was
 * discarded in the browser.
 *
 * When the POST fails the form stays mounted with every typed value intact and
 * offers a prefilled mailto:, which turns a failed request into a delivered
 * application rather than a lost one.
 */
export function WaitlistForm() {
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState("");
  const confirmation = useRef<HTMLDivElement>(null);

  const [name, setName] = useState("");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [problem, setProblem] = useState("");
  // Never filled by a human. A non-empty value server-side means a bot.
  const [website, setWebsite] = useState("");

  // Swapping the form for the confirmation is a silent change to anyone not
  // watching the screen, and it drops focus to <body>. Announce it and move
  // focus onto it.
  useEffect(() => {
    if (status === "ok") confirmation.current?.focus();
  }, [status]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (status === "submitting") return;

    setStatus("submitting");
    setError("");

    try {
      const response = await fetch("/api/waitlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, company, email, problem, website }),
        signal: AbortSignal.timeout(10_000),
      });

      if (!response.ok) {
        const body = await response.json().catch(() => null);
        setError(
          (body as { error?: string } | null)?.error ??
            "We could not record your application.",
        );
        setStatus("error");
        return;
      }

      setStatus("ok");
    } catch {
      setError("We could not reach the server.");
      setStatus("error");
    }
  }

  if (status === "ok") {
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
          We read every application. If your target fits — Sweden, a search you keep repeating —
          we&#39;ll reply within a few days to scope one search together.
        </p>
      </div>
    );
  }

  const submitting = status === "submitting";

  // The escape hatch: everything already typed, encoded into a mail the founder
  // receives directly. This is what makes a failed POST recoverable.
  const mailto = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(
    `Design partner application: ${name || "(no name)"} — ${company || "(no company)"}`,
  )}&body=${encodeURIComponent(
    [
      `Name: ${name}`,
      `Company: ${company}`,
      `Email: ${email}`,
      "",
      "What they sell, and who buys it:",
      problem,
    ].join("\n"),
  )}`;

  return (
    <form
      onSubmit={submit}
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
          What you sell, and who buys it
        </label>
        <textarea
          id="wl-problem"
          name="problem"
          className={styles.input}
          required
          placeholder="e.g. We sell a CSRD reporting tool to mid-sized Swedish companies. I need the person who owns reporting, roughly 40 new ones a month."
          value={problem}
          onChange={(e) => setProblem(e.target.value)}
          style={{ minHeight: 130, fontSize: 15, background: "#f3f2f2" }}
        />
      </div>

      {/* The honeypot. Hidden from sight and from the tab order, but present in the
          DOM and left empty by anything with eyes. */}
      <div style={OFFSCREEN} aria-hidden="true">
        <label htmlFor="wl-website">Website</label>
        <input
          id="wl-website"
          name="website"
          type="text"
          tabIndex={-1}
          autoComplete="off"
          value={website}
          onChange={(e) => setWebsite(e.target.value)}
        />
      </div>

      {status === "error" && (
        <div
          role="alert"
          style={{
            border: `2px solid ${ACCENT}`,
            background: "#fff2ef",
            padding: "16px 18px",
            fontSize: 15,
            lineHeight: 1.5,
          }}
        >
          <strong style={{ display: "block", marginBottom: 6 }}>That didn&#39;t send.</strong>
          <span style={{ color: "rgba(32,30,29,0.8)" }}>
            {error} Your answers are still here — try again, or{" "}
            <a href={mailto} style={{ color: ACCENT, fontWeight: 700 }}>
              send them to us by email
            </a>{" "}
            and we&#39;ll pick it up from there.
          </span>
        </div>
      )}

      <button
        type="submit"
        className="btn btn-accent"
        disabled={submitting}
        aria-busy={submitting}
        style={{
          alignSelf: "flex-start",
          border: "none",
          fontSize: 16,
          padding: "14px 26px",
          opacity: submitting ? 0.6 : 1,
          cursor: submitting ? "progress" : "pointer",
        }}
      >
        {submitting ? "Sending…" : "Apply as a design partner"}
      </button>

      {/* The prototype's fifth flex child. Its line ("not wired to a backend yet")
          stopped being true the moment /api/waitlist existed, so the slot keeps the
          panel's height and the eye-line under the button with a claim we can honour. */}
      <span style={{ fontSize: 13, color: "rgba(32,30,29,0.5)" }}>
        Goes straight to the founder&#39;s inbox — no mailing list, no automated sequence.
      </span>
    </form>
  );
}
