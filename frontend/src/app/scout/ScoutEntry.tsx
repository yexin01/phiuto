"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useReducer, useRef, useState, type FormEvent } from "react";

import { probeCapacity, readBrief, startRun } from "./engineClient";
import { PRIVACY_URL, RETENTION_DAYS } from "./live";
import { RunStatusBanner, bannerReasonFor, isBannerReason, type BannerReason } from "./RunStatusBanner";
import { initialScoutState, scoutReducer, visitorText } from "./scoutReducer";
import { scoutRunHref, type BriefReadback, type SignalType } from "./types";
import { MICRO, Note, VISUALLY_HIDDEN, buttonClass, plural, useInterval } from "./ui";

/** Sample websites for 1-click preview without typing. */
const SAMPLE_TARGETS = [
  {
    label: "🇸🇪 Nordic B2B SaaS",
    domain: "planhat.com",
    hint: "Customer success software • Targets RevOps, VP Customer Success, and Head of Growth roles.",
  },
  {
    label: "⚙️ Industrial Tech",
    domain: "hallstaverkstad.se",
    hint: "Heavy machining & assembly • Searches Nordic manufacturing registries and operations leads.",
  },
  {
    label: "🌿 CleanTech / ESG",
    domain: "einride.tech",
    hint: "Freight mobility & CSRD reporting • Flags sustainability and transport leadership hiring triggers.",
  },
] as const;

type SampleTarget = (typeof SAMPLE_TARGETS)[number];

/** How often the page asks whether the scout is taking runs. */
const PROBE_MS = 60_000;

const NOT_A_WEBSITE = "That doesn't look like a website. Try yourcompany.com.";

/**
 * The notice beside the button, word for word as the privacy notice's Part C gives it (frontend
 * contract, Addendum 4); "Privacy notice", the link, follows it. The days are configured, never
 * invented (`live.ts`).
 */
const NOTICE =
  "Phiuto reads public sources for the website you enter. Your IP address is kept in memory only, to limit abuse, " +
  `and your scout is deleted after ${plural(RETENTION_DAYS, "day")}.`;

/** "https://www.Example.com/" → "www.Example.com": what the visitor typed, without the scheme. */
function displayWebsite(raw: string): string {
  return raw.trim().replace(/^https?:\/\//i, "").replace(/\/+$/, "");
}

/**
 * A shape check only — the engine is the authority on what it will read (it refuses private
 * addresses and hosts it never opens). Accepts "example.com", "https://example.com/about", IDN
 * hosts; refuses IPs, single labels, credentials and other schemes.
 */
function websiteProblem(raw: string): string | null {
  const text = raw.trim();
  if (!text) return "Type your company's website, like yourcompany.com.";
  const rest = text.replace(/^https?:\/\//i, "");
  if (/\s/.test(rest) || rest.includes("@") || rest.includes("://")) return NOT_A_WEBSITE;
  let host: string;
  try {
    host = new URL(`https://${rest}`).hostname;
  } catch {
    return NOT_A_WEBSITE;
  }
  const labels = host.split(".");
  const tld = labels[labels.length - 1] ?? "";
  const labelsOk = labels.every((l) => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(l));
  return labels.length >= 2 && labelsOk && /^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$/.test(tld) ? null : NOT_A_WEBSITE;
}

/**
 * The one field and the one button. Asks the engine on mount and every minute whether it is taking
 * runs, and says why not in words; a refusal with a Retry-After counts down and re-enables the
 * button at zero. The privacy notice is said before the button — in the text and in tab order —
 * and without one the button stays disabled (ledger Ruling 36, contract Addendum 4). A started run
 * goes straight to its share link, whose token rides in the fragment.
 *
 * Until React has hydrated the page the form is plain HTML, and a plain form submits itself: Enter
 * would load `/scout?…` with whatever the field sends, into the site's access logs and the
 * browser's history. So the field has no `name` (a form sends nothing it cannot name) and the
 * button stays disabled until hydration.
 */
export function ScoutEntry() {
  const router = useRouter();
  const inputId = useId();
  const noteId = useId();
  const privacyId = useId();
  const input = useRef<HTMLInputElement>(null);
  // a visitor can leave /scout while the start request is out: nothing is dispatched after that
  const mounted = useRef(false);
  const previewRequest = useRef(0);
  const [hydrated, setHydrated] = useState(false);

  const [website, setWebsite] = useState("");
  const [offer, setOffer] = useState("");
  const [personas, setPersonas] = useState("");
  const [signals, setSignals] = useState<SignalType[]>([]);
  const [readback, setReadback] = useState<BriefReadback | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [selectedSample, setSelectedSample] = useState<SampleTarget | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [state, dispatch] = useReducer(scoutReducer, initialScoutState);
  const [capacity, setCapacity] = useState<BannerReason | null>(null);
  const [until, setUntil] = useState(0);
  const [now, setNow] = useState(0);

  useEffect(() => {
    mounted.current = true;
    setHydrated(true);
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    const probe = async () => {
      const res = await probeCapacity({ signal: controller.signal });
      if (cancelled) return;
      if (res.ok) {
        const { mode, accepting, reason } = res.data;
        // an engine in any other mode answers every public route with a 404: it is not the scout
        if (mode !== "public") setCapacity("not_configured");
        else setCapacity(accepting ? null : reason === "ok" ? "concurrency" : reason);
      } else if (res.code !== "aborted") {
        setCapacity(bannerReasonFor(res.code, res.status));
      }
    };
    void probe();
    const timer = setInterval(() => void probe(), PROBE_MS);
    return () => {
      cancelled = true;
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const secondsLeft = until > now ? Math.ceil((until - now) / 1000) : 0;
  useInterval(() => setNow(Date.now()), secondsLeft > 0 ? 1000 : null);

  const refused = state.phase === "refused" && state.error && isBannerReason(state.error.code) ? state.error.code : null;
  // a timed refusal lifts at zero; an untimed one (the engine unreachable) stands until the next try
  const refusal = refused && (state.retryAfter === null || secondsLeft > 0) ? refused : null;
  const banner = refusal ?? capacity;
  // unreachable is worth retrying by hand; a full day, a busy hour, no engine or no notice is not
  const blocked =
    PRIVACY_URL === "" || (refusal !== null && refusal !== "network") || (capacity !== null && capacity !== "network");
  const busy = state.phase === "starting" || state.phase === "live";

  const invalidatePreview = () => {
    previewRequest.current += 1;
    setReadback(null);
    setPreviewing(false);
  };

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!hydrated || busy || blocked) return;
    const problem = websiteProblem(website);
    if (problem) {
      setFieldError(problem);
      input.current?.focus();
      return;
    }
    setFieldError(null);
    const brief = {
      ...(offer.trim() ? { offer: offer.trim() } : {}),
      personas: personas.split(",").map((value) => value.trim()).filter(Boolean),
      signals,
    };
    if (!readback) {
      const requestId = ++previewRequest.current;
      setPreviewing(true);
      const preview = await readBrief(website.trim(), brief);
      if (!mounted.current || requestId !== previewRequest.current) return;
      setPreviewing(false);
      if (preview.ok) {
        setReadback(preview.data);
        return;
      }
      setFieldError(preview.message || "We could not read that brief yet.");
      return;
    }
    dispatch({ type: "START", website: website.trim() });

    const res = await startRun(website.trim(), brief);
    // the visitor has left /scout meanwhile: never pull them back to a run page
    if (!mounted.current) return;
    if (res.ok) {
      dispatch({ type: "STARTED", runId: res.data.id });
      router.push(scoutRunHref(res.data.id));
      return;
    }
    if (res.status === 400 || res.status === 422) {
      // only these two are about what was typed: the engine's own sentence for a 400, ours for
      // a 422 ("validation" is a machine's) — under the field it is about
      dispatch({ type: "REFUSED", code: res.code, message: res.message });
      setFieldError((res.status === 400 && visitorText(res.message)) || NOT_A_WEBSITE);
      input.current?.focus();
      return;
    }
    // Anything the banner has no words for — a 404 or 405 from a mistyped engine address, a 403
    // CSRF refusal, a 413 — is not the visitor's mistake: say we can't reach the scout.
    const reason = bannerReasonFor(res.code, res.status) ?? "network";
    dispatch({
      type: "REFUSED",
      code: reason,
      message: res.message,
      ...(res.retryAfter === undefined ? {} : { retryAfter: res.retryAfter }),
    });
    const t = Date.now();
    setNow(t);
    setUntil(t + (res.retryAfter ?? 0) * 1000);
  };

  const shown = displayWebsite(website);

  return (
    <div style={{ maxWidth: 680 }}>
      <form onSubmit={submit} noValidate>
        <label className="label" htmlFor={inputId}>
          Your website
        </label>
        {/* before the button in reading and tab order: what happens to the website is said before it is sent */}
        <Note id={privacyId} style={{ marginBottom: "var(--space-3)", maxWidth: "62ch" }}>
          {PRIVACY_URL ? (
            <>
              {NOTICE}{" "}
              <a href={PRIVACY_URL} target="_blank" rel="noopener noreferrer" className={buttonClass("inline")}>
                Privacy notice
                <span style={VISUALLY_HIDDEN}> (opens in a new tab)</span>
              </a>
            </>
          ) : (
            "The scout isn't open yet: its privacy notice hasn't been published."
          )}
        </Note>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-3)", alignItems: "stretch" }}>
          <input
            ref={input}
            id={inputId}
            className="input"
            type="text"
            inputMode="url"
            autoComplete="url"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            enterKeyHint="go"
            placeholder="yourcompany.com"
            value={website}
            onChange={(e) => {
              setWebsite(e.target.value);
              setReadback(null);
              invalidatePreview();
              if (selectedSample && e.target.value !== selectedSample.domain) setSelectedSample(null);
              if (fieldError) setFieldError(null);
            }}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={`${privacyId} ${noteId}`}
            style={{
              flex: "1 1 280px",
              width: "auto",
              minWidth: "min(280px, 100%)",
              minHeight: 50,
              ...(fieldError ? { borderColor: "var(--color-cut)" } : null),
            }}
          />
          <button
            type="submit"
            className={buttonClass("ink")}
            disabled={!hydrated || busy || previewing || blocked}
            style={{ minHeight: 50, padding: "0 26px", fontSize: 16, minWidth: "min(160px, 100%)" }}
          >
            {busy ? "Starting…" : previewing ? "Reading the brief…" : readback ? "Confirm and scout" : "Review the brief"}
          </button>
        </div>

        {/* 1-Click Example Target Chips for quick preview without typing */}
        <div style={{ marginTop: "var(--space-3)", display: "grid", gap: "var(--space-1)" }}>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--space-2)" }}>
            <span style={{ ...MICRO, color: "var(--color-graphite)", marginRight: "var(--space-1)" }}>
              Or try an example:
            </span>
            {SAMPLE_TARGETS.map((sample) => {
              const active = website === sample.domain;
              return (
                <button
                  key={sample.domain}
                  type="button"
                  className={buttonClass(active ? "ink" : "outline")}
                  onClick={() => {
                    setWebsite(sample.domain);
                    setReadback(null);
                    invalidatePreview();
                    setSelectedSample(sample);
                    if (fieldError) setFieldError(null);
                    input.current?.focus();
                  }}
                  style={{
                    fontSize: "var(--text-micro)",
                    padding: "3px 10px",
                    minHeight: 28,
                    cursor: "pointer",
                  }}
                >
                  {sample.label}
                </button>
              );
            })}
          </div>
          {selectedSample && website === selectedSample.domain ? (
            <p style={{ ...MICRO, color: "var(--color-graphite)", margin: "4px 0 0", fontStyle: "italic" }}>
              💡 {selectedSample.hint}
            </p>
          ) : null}
        </div>

        <details style={{ marginTop: "var(--space-4)" }}>
          <summary style={{ cursor: "pointer", fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 }}>Add context (optional)</summary>
          <div style={{ display: "grid", gap: "var(--space-3)", marginTop: "var(--space-3)", padding: "var(--space-3)", border: "1px solid var(--color-hairline)" }}>
            <label className="label" htmlFor={`${inputId}-offer`}>What do you sell?</label>
            <input id={`${inputId}-offer`} className="input" value={offer} onChange={(event) => { setOffer(event.target.value); invalidatePreview(); }} placeholder="A short description of the offer" maxLength={500} />
            <label className="label" htmlFor={`${inputId}-personas`}>Who should Scout look for?</label>
            <input id={`${inputId}-personas`} className="input" value={personas} onChange={(event) => { setPersonas(event.target.value); invalidatePreview(); }} placeholder="Roles, separated by commas" maxLength={2500} />
            <label className="label" htmlFor={`${inputId}-signals`}>Which signals matter?</label>
            <select id={`${inputId}-signals`} className="input" multiple value={signals} onChange={(event) => { setSignals(Array.from(event.target.selectedOptions, (option) => option.value as SignalType)); invalidatePreview(); }}>
              <option value="hiring_relevant_role">Hiring for a relevant role</option>
              <option value="regulatory_obligation">Regulatory obligation</option>
              <option value="funding">Funding</option>
              <option value="leadership_change">Leadership change</option>
              <option value="expansion">Expansion</option>
              <option value="product_launch">Product launch</option>
              <option value="news_mention">News mention</option>
              <option value="competitor_footprint">Competitor footprint</option>
            </select>
            <p className="hint" style={{ margin: 0 }}>This context guides the search; Scout still shows the public evidence behind each result.</p>
          </div>
        </details>

        <Note id={noteId} live="polite" tone={fieldError ? "cut" : "graphite"} style={{ marginTop: "var(--space-2)" }}>
          {fieldError ??
            (busy && shown
              ? `Starting your scout for ${shown}…`
              : "No account and no email. You get a link, and that link is the only way back to your scout.")}
        </Note>
        {readback ? (
          <section aria-live="polite" style={{ marginTop: "var(--space-4)", padding: "var(--space-3)", border: "1px solid var(--color-pencil)", background: "var(--color-paper)" }}>
            <h2 style={{ margin: "0 0 var(--space-2)", fontSize: "var(--text-h3)" }}>Check the brief</h2>
            <p style={{ margin: "0 0 var(--space-3)", color: "var(--color-ink-2)" }}>{readback.plan_summary}</p>
            <div style={{ display: "grid", gap: "var(--space-1)", fontSize: "var(--text-ui)" }}>
              <span><strong>Offer:</strong> {readback.offer.value || "Not specified"}</span>
              <span><strong>Market:</strong> {readback.market.value || "Scout will infer from the site"}</span>
              <span><strong>Roles:</strong> {readback.personas.map((field) => field.value).join(", ") || "Scout will look for relevant roles"}</span>
              <span><strong>Signals:</strong> {readback.signals.map((field) => field.value).join(", ") || "Any dated buying signal"}</span>
            </div>
            <button type="button" className={buttonClass("quiet")} onClick={() => setReadback(null)} style={{ marginTop: "var(--space-3)" }}>Adjust the brief</button>
          </section>
        ) : null}

        <noscript>
          <p className="hint" style={{ margin: "var(--space-2) 0 0", color: "var(--color-text)" }}>
            A scout runs live in the page, so it needs JavaScript to start.
          </p>
        </noscript>
      </form>

      <div style={{ marginTop: banner ? "var(--space-4)" : 0 }}>
        <RunStatusBanner reason={banner} secondsLeft={banner === "rate_limited" ? secondsLeft : null} />
      </div>
    </div>
  );
}
