"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useReducer, useRef, useState, type FormEvent } from "react";

import { probeCapacity, readBrief, startRun } from "./engineClient";
import { PRIVACY_URL, RETENTION_DAYS } from "./live";
import { RunStatusBanner, bannerReasonFor, isBannerReason, type BannerReason } from "./RunStatusBanner";
import { StageRail } from "@/components/StageRail";
import { CONTACT_LABEL, LINKEDIN_URL, routes } from "@/lib/site";
import { initialScoutState, scoutReducer, visitorText } from "./scoutReducer";
import { scoutRunHref, type BriefReadback, type SignalType } from "./types";
import { MICRO, Note, VISUALLY_HIDDEN, buttonClass, plural, useInterval } from "./ui";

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

/** The signals the engine accepts in a brief (its own list, `PUBLIC_SIGNAL_TYPES`), in the words the page uses. */
const SIGNAL_CHOICES: readonly { value: SignalType; label: string }[] = [
  { value: "hiring_relevant_role", label: "Hiring for a relevant role" },
  { value: "regulatory_obligation", label: "Regulatory obligation" },
  { value: "funding", label: "Funding" },
  { value: "leadership_change", label: "Leadership change" },
  { value: "expansion", label: "Expansion" },
  { value: "product_launch", label: "Product launch" },
  { value: "news_mention", label: "News mention" },
  { value: "competitor_footprint", label: "Competitor footprint" },
];

/** The engine's refusals that are about the plan's own fields, not the website. */
const PLAN_REFUSALS = ["brief_too_long", "brief_too_many", "brief_not_roles", "market_too_many", "market_unknown"];

/** What the engine calls a field it was not given, in the words of the plan's labels. */
const UNKNOWN_LABEL: Record<string, string> = { offer: "what you sell", market: "region", personas: "roles", signals: "signals" };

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
  const [market, setMarket] = useState("");
  const [signals, setSignals] = useState<SignalType[]>([]);
  const [readback, setReadback] = useState<BriefReadback | null>(null);
  const [previewing, setPreviewing] = useState(false);
  // the plan was edited after the engine read it: it is checked again before the scout starts
  const [stale, setStale] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const readbackHeading = useRef<HTMLHeadingElement>(null);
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

  // The read-back appears below the fold of a long form: move focus to it so it is seen and announced.
  useEffect(() => {
    if (readback) readbackHeading.current?.focus();
  }, [readback]);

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
    setStale(false);
    setPlanError(null);
  };

  // an edit in the plan keeps the plan on screen, and asks the engine to read it again before anything starts
  const editPlan = () => {
    previewRequest.current += 1;
    setPreviewing(false);
    setStale(true);
    setPlanError(null);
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
      ...(market.trim() ? { market: market.trim() } : {}),
      ...(offer.trim() ? { offer: offer.trim() } : {}),
      personas: personas.split(",").map((value) => value.trim()).filter(Boolean),
      signals,
    };
    if (!readback || stale) {
      const requestId = ++previewRequest.current;
      setPreviewing(true);
      setPlanError(null);
      const preview = await readBrief(website.trim(), brief);
      if (!mounted.current || requestId !== previewRequest.current) return;
      setPreviewing(false);
      if (preview.ok) {
        setReadback(preview.data);
        setStale(false);
        return;
      }
      // an engine we could not reach is not a fault in the brief: say so, rather than blame what was typed
      const unreachable = bannerReasonFor(preview.code, preview.status) === "network";
      const message = preview.message || (unreachable ? "We can't reach the scout right now. Try again in a moment." : "We could not read that brief yet.");
      if (readback) setPlanError(message);
      else setFieldError(message);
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
    if (res.status === 400 && PLAN_REFUSALS.includes(res.code)) {
      // the engine's sentence about the plan's own fields: it belongs in the plan, not under the website
      dispatch({ type: "REFUSED", code: res.code, message: res.message });
      setPlanError(visitorText(res.message) || "The scout could not use that plan. Check the fields and update it.");
      setStale(true);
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
    <div style={{ maxWidth: 680, minWidth: 0 }}>
      <form onSubmit={submit} noValidate>
        <div style={{ marginBottom: "var(--space-6)" }}>
          <StageRail current={readback ? "plan" : "brief"} />
        </div>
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
            {busy ? "Starting…" : previewing ? "Reading the brief…" : readback ? (stale ? "Update the plan" : "Confirm and scout") : "Review the brief"}
          </button>
        </div>

        {/* No chip starts a real run on someone else's website: a finished sample is one click away. */}
        <p style={{ ...MICRO, color: "var(--color-graphite)", margin: "var(--space-3) 0 0" }}>
          No website to hand, or want to see a result first?{" "}
          <Link href={routes.demoScout} className={buttonClass("inline")}>
            See a sample run
          </Link>{" "}
          (fictional data).
        </p>

        {/* once the plan is on screen its own fields take over: the same inputs are not shown twice */}
        {readback ? null : (
          <details style={{ marginTop: "var(--space-4)" }}>
            <summary style={{ cursor: "pointer", fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", fontWeight: 650 }}>Add context (optional)</summary>
            <div style={{ display: "grid", gap: "var(--space-3)", marginTop: "var(--space-3)", padding: "var(--space-3)", border: "1px solid var(--color-hairline)" }}>
              <label className="label" htmlFor={`${inputId}-offer`}>What do you sell?</label>
              <input id={`${inputId}-offer`} className="input" value={offer} onChange={(event) => { setOffer(event.target.value); invalidatePreview(); }} placeholder="A short description of the offer" maxLength={500} />
              <label className="label" htmlFor={`${inputId}-personas`}>Which roles do you sell to?</label>
              <input id={`${inputId}-personas`} className="input" value={personas} onChange={(event) => { setPersonas(event.target.value); invalidatePreview(); }} placeholder="Roles, separated by commas" maxLength={2500} />
              <label className="label" htmlFor={`${inputId}-market`}>Where should it look?</label>
              <input id={`${inputId}-market`} className="input" value={market} onChange={(event) => { setMarket(event.target.value); invalidatePreview(); }} placeholder="Countries or regions, separated by commas" maxLength={200} />
              <label className="label" htmlFor={`${inputId}-signals`}>Which signals matter?</label>
              <select id={`${inputId}-signals`} className="input" multiple value={signals} onChange={(event) => { setSignals(Array.from(event.target.selectedOptions, (option) => option.value as SignalType)); invalidatePreview(); }}>
                {SIGNAL_CHOICES.map((choice) => (
                  <option key={choice.value} value={choice.value}>{choice.label}</option>
                ))}
              </select>
              <p className="hint" style={{ margin: 0 }}>This context guides the search. The scout still shows the public evidence behind each result.</p>
            </div>
          </details>
        )}

        <p style={{ ...MICRO, fontWeight: 400, fontSize: "var(--text-note)", color: "var(--color-graphite)", margin: "var(--space-3) 0 0", maxWidth: "62ch", lineHeight: 1.55 }}>
          What happens: the scout reads your site, searches registers (Sweden, Norway and Finland today) and job ads (Sweden today), company websites and the open web for companies that fit, and shows each source it used. It has no fixed duration and stops at a time and
          cost limit, so you can close the tab and come back with your link. You get companies and the role to reach,
          never a named person.
        </p>

        <Note id={noteId} live="polite" tone={fieldError ? "cut" : "graphite"} style={{ marginTop: "var(--space-2)" }}>
          {fieldError ??
            (busy && shown
              ? `Starting your scout for ${shown}…`
              : "No account and no email. You get a link, and that link is the only way back to your scout.")}
        </Note>
        {readback ? (
          <section aria-labelledby={`${inputId}-plan`} className="op-panel">
            <h2 id={`${inputId}-plan`} ref={readbackHeading} tabIndex={-1} style={{ margin: 0, fontSize: "var(--text-h3)", fontWeight: 520 }}>
              The plan
            </h2>
            <p style={{ margin: 0, color: "var(--color-ink-2)" }}>{readback.plan_summary}</p>
            <p className="op-panel-note">Change any of these. They are sent to the scout when it starts. Nothing has run yet.</p>

            <label className="label" htmlFor={`${inputId}-plan-offer`}>What you sell</label>
            <input id={`${inputId}-plan-offer`} className="input" value={offer} onChange={(event) => { setOffer(event.target.value); editPlan(); }} placeholder="A short description of the offer" maxLength={500} />
            <label className="label" htmlFor={`${inputId}-plan-personas`}>Roles to reach</label>
            <input id={`${inputId}-plan-personas`} className="input" value={personas} onChange={(event) => { setPersonas(event.target.value); editPlan(); }} placeholder="Roles, separated by commas" maxLength={2500} />
            <label className="label" htmlFor={`${inputId}-plan-market`}>Region</label>
            <input id={`${inputId}-plan-market`} className="input" value={market} onChange={(event) => { setMarket(event.target.value); editPlan(); }} placeholder="Countries or regions, separated by commas" maxLength={200} aria-describedby={`${inputId}-plan-market-note`} />
            <p id={`${inputId}-plan-market-note`} className="hint" style={{ margin: 0 }}>Up to five. Left blank, the scout uses the region your site names, then your own country, then Sweden.</p>

            <div role="group" aria-labelledby={`${inputId}-plan-signals`} style={{ display: "grid", gap: "var(--space-2)" }}>
              <span id={`${inputId}-plan-signals`} className="label" style={{ margin: 0 }}>Signals to look for</span>
              <div className="op-pick">
                {SIGNAL_CHOICES.map((choice) => {
                  const on = signals.includes(choice.value);
                  return (
                    <button
                      key={choice.value}
                      type="button"
                      className="chip"
                      aria-pressed={on}
                      onClick={() => {
                        setSignals(on ? signals.filter((value) => value !== choice.value) : [...signals, choice.value]);
                        editPlan();
                      }}
                    >
                      {choice.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div style={{ display: "grid", gap: "var(--space-1)", fontSize: "var(--text-ui)" }}>
              <p className="op-panel-title">Sources it will use</p>
              <p className="op-panel-note">
                Registers (Sweden, Norway and Finland today), job ads (Sweden today), company websites, news, filings and web search. The scout chooses them; this is not a setting.
              </p>
            </div>
            <div style={{ display: "grid", gap: "var(--space-1)", fontSize: "var(--text-ui)" }}>
              <p className="op-panel-title">Will not do</p>
              <p className="op-panel-note">Name people, read anything behind a login, or open LinkedIn or Reddit pages. A company&apos;s LinkedIn page can appear only as a search result.</p>
            </div>

            {readback.unknowns.length ? (
              <p className="op-panel-note">
                Not given, so the scout works these out from your site: {readback.unknowns.map((key) => UNKNOWN_LABEL[key] ?? key).join(", ")}.
              </p>
            ) : null}
            <Note live="polite" tone={planError ? "cut" : "graphite"}>
              {planError ?? (stale ? "You changed the plan. Update it so the scout checks it before anything starts." : "")}
            </Note>
            <p style={{ margin: 0, color: "var(--color-ink-2)", fontSize: "var(--text-ui)" }}>Pressing “Confirm and scout” starts a real search.</p>
            <button type="button" className={buttonClass("quiet")} onClick={() => { setReadback(null); setStale(false); setPlanError(null); input.current?.focus(); }} style={{ marginTop: "var(--space-2)", justifySelf: "start" }}>Back to the brief</button>
          </section>
        ) : null}

        <noscript>
          <p className="hint" style={{ margin: "var(--space-2) 0 0", color: "var(--color-text)" }}>
            A scout runs live in the page, so it needs JavaScript to start.
          </p>
        </noscript>
      </form>

      {/* one block for every state that is not "ready": what is happening, and what to do about it */}
      <div style={{ marginTop: banner || blocked ? "var(--space-4)" : 0 }}>
        <RunStatusBanner reason={banner} secondsLeft={banner === "rate_limited" ? secondsLeft : null}>
          {blocked || banner ? (
            <p className="op-status-do">
              In the meantime:{" "}
              <Link href={routes.demoScout} className={buttonClass("inline")}>
                see a sample run
              </Link>{" "}
              or{" "}
              <a href={LINKEDIN_URL} target="_blank" rel="noopener noreferrer" className={buttonClass("inline")}>
                {CONTACT_LABEL.toLowerCase()}
                <span style={VISUALLY_HIDDEN}> (opens in a new tab)</span>
              </a>
              .
            </p>
          ) : null}
        </RunStatusBanner>
      </div>
    </div>
  );
}
