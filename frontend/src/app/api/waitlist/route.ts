/**
 * The design-partner application endpoint.
 *
 * The order of the two sinks is the whole design. The notification email is sent
 * first and must succeed; the database insert follows in its own try/catch and can
 * never fail the request.
 *
 * Supabase's free tier pauses a project after ~7 days of low traffic, which at zero
 * users is a certainty rather than a risk. A database-first handler would therefore
 * drop applications exactly as the old client-only form did — but silently, and we
 * would believe it was fixed.
 *
 * Three sinks in total, in descending order of reliability: the founder's inbox, the
 * database, and the Vercel runtime log. The browser adds a fourth when all three
 * fail — see the mailto: fallback in WaitlistForm.
 *
 * Deliberately no `export const runtime` / `dynamic`: nodejs is already the default
 * and a POST handler is never statically cached. Both lines would be cargo cult.
 */

/** Max accepted length per field. Longer input is a bot or a paste accident. */
const LIMITS = { name: 120, company: 160, email: 254, problem: 5000 } as const;

type Field = keyof typeof LIMITS;
const FIELDS = Object.keys(LIMITS) as Field[];

export type WaitlistPayload = Record<Field, string>;

/**
 * The field a human never sees and never fills. Named plausibly so a naive bot
 * fills it; `website` is not an autocomplete token, so password managers leave it
 * alone.
 */
const HONEYPOT = "website";

/** Deliberately loose. Deliverability is proven by replying, not by a parser. */
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Both outbound calls; well under Vercel's function ceiling. */
const TIMEOUT_MS = 8000;

type Validated = { ok: true; data: WaitlistPayload } | { ok: false; error: string };

function validate(body: Record<string, unknown>): Validated {
  const data = {} as WaitlistPayload;

  for (const field of FIELDS) {
    const value = body[field];
    if (typeof value !== "string" || !value.trim()) {
      return { ok: false, error: "Please fill in every field." };
    }
    const trimmed = value.trim();
    if (trimmed.length > LIMITS[field]) {
      return { ok: false, error: `That ${field} is longer than we can accept.` };
    }
    data[field] = trimmed;
  }

  if (!EMAIL.test(data.email)) {
    return { ok: false, error: "That email address does not look right." };
  }

  return { ok: true, data };
}

/**
 * The sink that must succeed.
 *
 * `onboarding@resend.dev` is Resend's shared sender: it delivers only to the Resend
 * account owner's own address, which is exactly and only what a founder
 * notification needs — and it means no sending domain, no DKIM/SPF records in
 * Cloudflare, and no deliverability risk. Set WAITLIST_NOTIFY_FROM once phiuto.com
 * is verified as a sending domain.
 */
async function notify(data: WaitlistPayload): Promise<void> {
  const key = process.env.RESEND_API_KEY;
  const to = process.env.WAITLIST_NOTIFY_TO;
  if (!key || !to) {
    throw new Error("RESEND_API_KEY and WAITLIST_NOTIFY_TO must both be set");
  }

  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${key}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      from: process.env.WAITLIST_NOTIFY_FROM ?? "Phiuto <onboarding@resend.dev>",
      to: [to],
      // So replying in the mail client answers the applicant directly.
      reply_to: data.email,
      subject: `Design partner: ${data.name} — ${data.company}`,
      text: [
        `Name:    ${data.name}`,
        `Company: ${data.company}`,
        `Email:   ${data.email}`,
        "",
        "Recurring data problem:",
        data.problem,
      ].join("\n"),
    }),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });

  if (!response.ok) {
    throw new Error(`Resend ${response.status}: ${await response.text()}`);
  }
}

/**
 * Best-effort second sink, written through PostgREST so the app takes on no new
 * dependency for one INSERT. The secret key never reaches the browser: this runs
 * server-side and the var carries no NEXT_PUBLIC_ prefix.
 *
 * Returns "skipped" before the project exists, so step 1 ships without waiting on a
 * vendor signup.
 */
async function persist(data: WaitlistPayload): Promise<"written" | "skipped"> {
  const url = process.env.SUPABASE_URL;
  const key = process.env.SUPABASE_SECRET_KEY;
  if (!url || !key) return "skipped";

  const response = await fetch(`${url.replace(/\/$/, "")}/rest/v1/waitlist_application`, {
    method: "POST",
    headers: {
      apikey: key,
      Authorization: `Bearer ${key}`,
      "Content-Type": "application/json",
      // The table grants no SELECT to anyone, so asking for the row back would 401.
      Prefer: "return=minimal",
    },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });

  if (!response.ok) {
    throw new Error(`Supabase ${response.status}: ${await response.text()}`);
  }
  return "written";
}

export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try {
    const parsed: unknown = await request.json();
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      throw new Error("not an object");
    }
    body = parsed as Record<string, unknown>;
  } catch {
    return Response.json({ error: "Malformed request." }, { status: 400 });
  }

  // A bot that fills the honeypot gets the same 200 a human gets. Telling it
  // otherwise only teaches it to retry without the field.
  const trap = body[HONEYPOT];
  if (typeof trap === "string" && trap.trim() !== "") {
    return Response.json({ ok: true });
  }

  const result = validate(body);
  if (!result.ok) {
    return Response.json({ error: result.error }, { status: 400 });
  }
  const { data } = result;

  // Third sink, written before any I/O so an application survives even when both
  // network calls fail. Vercel keeps runtime logs 1 hour on Hobby, 1 day on Pro.
  console.log("[waitlist] application", JSON.stringify(data));

  try {
    await notify(data);
  } catch (error) {
    console.error("[waitlist] EMAIL FAILED — application at risk", JSON.stringify(data), error);
    return Response.json(
      { error: "We could not record your application." },
      { status: 500 },
    );
  }

  try {
    if ((await persist(data)) === "skipped") {
      console.warn("[waitlist] no database configured — email only");
    }
  } catch (error) {
    // Deliberately swallowed. The email is already delivered, so the application is
    // safe and the applicant deserves the truthful confirmation.
    console.error("[waitlist] database insert failed (email sent)", JSON.stringify(data), error);
  }

  return Response.json({ ok: true });
}
