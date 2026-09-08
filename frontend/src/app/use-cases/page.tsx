import type { Metadata } from "next";
import Link from "next/link";
import { Kicker, Section } from "@/components/Section";
import { NextPageLink } from "@/components/NextPageLink";
import { CTA_LABEL, routes, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

export const metadata: Metadata = pageMetadata({
  title: "Use cases",
  description:
    "Who these sales leads are built for first — founder-led sellers and small B2B teams with no installed base to diff against — the brief each one writes, and what comes back.",
  path: "/use-cases",
});

type UseCase = {
  id: string;
  who: string;
  status: "Built for this" | "Second" | "Later";
  headline: string;
  today: string;
  /** The literal input a person in this seat would type. */
  brief: string;
  returns: string[];
  /** The follow-up that only matters months later — the reason to stay. */
  months: string;
  /** What we are honest about not having solved yet. Only on the deferred ones. */
  caveat?: string;
};

const CASES: UseCase[] = [
  {
    id: "founder",
    who: "Founder-led and solo sellers",
    status: "Built for this",
    headline: "You are the whole sales team, and every lead is yours to find.",
    today:
      "You have been told to do outbound. There is no team, no RevOps, and nobody to hand a list to. You have a list tool, an email finder, a verifier, a sequencer and a spreadsheet open right now, and you still do not know which hundred companies to work — because nothing you have is telling you who became reachable this week.",
    brief:
      "We sell HIPAA-compliant scheduling to 5–30 provider dental groups in the US Midwest.",
    returns: [
      "one place instead of five tabs, and no migration — keep the sequencer you warmed up",
      "named practices, each with the sentence that made it match",
      "the owner or the practice manager — the person who actually signs at that size",
      "an address with a state, and the projected bounce before you send anything",
      "a dated reason to write, or an honest blank where there is not one",
    ],
    months:
      "By month four you have written to two hundred people and booked a handful of meetings. Those meetings are not the asset. The asset is that the brief is still running on all two hundred — so when one turns up as head of operations at a bigger group, we tell you that week, with your old thread attached.",
  },
  {
    id: "team",
    who: "Small B2B sales teams",
    status: "Built for this",
    headline: "Two to ten people selling, no RevOps, and a stack nobody can fully justify.",
    today:
      "Four or five partly-used tools, each bought to patch the last one. A credit bill nobody can predict. A CRM full of contacts who left. Nobody notices when a past champion lands somewhere new, because noticing that is a separate product with a separate price — and you are being asked to consolidate, not add.",
    brief:
      "Companies like our eleven best customers — list attached — plus anyone hiring for the role that signals our problem.",
    returns: [
      "one line item instead of a contact subscription plus a signal tool",
      "writes into HubSpot or Pipedrive natively, not via a CSV round trip",
      "one tool your team actually opens, instead of four nobody can fully justify",
      "a weekly digest of what changed, pushed to Slack — not another dashboard to remember",
    ],
    months:
      "Your champion at an existing account moves to a company that was never on your list. That one lead converts better than anything else your team sends this quarter — and today nobody would know to send it.",
  },
  {
    id: "agency",
    who: "Agencies and fractional GTM",
    status: "Second",
    headline: "A bad list burns domains you spent weeks warming — and that costs a client.",
    today:
      "You need per-client isolation on day one, and you need to know the projected bounce before a send, because the cost of getting it wrong is not a credit — it is a domain and a retainer.",
    brief: "Client 7 — B2B logistics software, 50–500 headcount, DACH and Benelux.",
    returns: [
      "separate workspaces per client, with reporting that does not leak between them",
      "projected bounce and per-country send legality gating before anything leaves",
      "an API and MCP access, so it slots into whatever you have already built",
      "hand the monitored list to Instantly or Smartlead if that is your sending stack",
    ],
    months:
      "The retainer conversation stops being about volume delivered and starts being about accounts the brief is still running on — which is a much harder thing for a client to replace.",
    caveat:
      "Second, deliberately. Opening an agency front door before the single-operator experience is finished is how a product ends up with a great score from power users and a bad one from everyone else.",
  },
  {
    id: "local",
    who: "Selling into local and offline SMB",
    status: "Later",
    headline: "Owner-operators are not in the databases at all.",
    today:
      "Home services, clinics, restaurants, contractors. The mainstream tools return a VP of Marketing at a company that has no VP of Marketing, because they are built on a professional network these people never joined. The current substitute is a maps scraper and a virtual assistant.",
    brief: "Independent HVAC contractors, 8–40 technicians, Texas and Oklahoma.",
    returns: [
      "registries and company sites rather than a professional network — the same architecture that makes us durable everywhere else",
      "the owner, because at this size there is nobody else",
      "licence and registration data as the qualifying evidence",
    ],
    months:
      "Ownership and licence status change constantly in these verticals, which makes them the segment where a monitored list is worth the most — and the one where a downloaded list is worth the least.",
    caveat:
      "Later, and honestly so. This needs its own sourcing design: the obvious mapping providers forbid using their content to build lists, so the data path has to be built rather than bought.",
  },
  {
    id: "recruiting",
    who: "Recruiting",
    status: "Later",
    headline: "The same primitives, a longer horizon, and a different definition of a good lead.",
    today:
      "Find people like this one, get a way to reach them, follow up over months. Mechanically identical — and sourcing that stops mid-month when credits run out is the same complaint, in a different vertical.",
    brief: "Backend engineers who left a Series B in the last 90 days, Berlin.",
    returns: [
      "the same named-person record, with the date they left and where they went",
      "a job change is the signal rather than a nuisance",
    ],
    months:
      "The follow-up horizon in recruiting is measured in years, which is exactly the shape of product this is.",
    caveat:
      "Not being built now. A good lead here means fit plus availability rather than budget authority, which is a different scoring model — and the most obvious source of developer profiles explicitly forbids using it to contact people.",
  },
];

const STATUS_STYLE: Record<UseCase["status"], React.CSSProperties> = {
  "Built for this": { color: ACCENT, borderColor: ACCENT },
  Second: { color: "rgba(32,30,29,0.6)", borderColor: "rgba(32,30,29,0.5)" },
  Later: { color: "rgba(32,30,29,0.45)", borderColor: "rgba(32,30,29,0.3)" },
};

export default function UseCasesPage() {
  return (
    <>
      <Section
        label="Use cases intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Use cases</Kicker>
        <h1
          data-reveal="1"
          style={{
            fontSize: "clamp(38px,5vw,64px)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.03,
            margin: "0 0 20px",
            maxWidth: 980,
          }}
        >
          Built first for the people the incumbents cannot reach.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Every product that keeps your buyers current needs an installed base to diff against. If
          you do not have one, you are not a smaller version of that customer — the list has to be
          searched for rather than imported. Two of the five below are what we build for now. The
          other three say so.
        </p>
      </Section>

      {CASES.map((c, idx) => (
        <Section key={c.id} id={c.id} label={c.who}>
          <div
            data-reveal="0"
            style={{
              display: "flex",
              gap: 14,
              alignItems: "center",
              flexWrap: "wrap",
              margin: "0 0 24px",
            }}
          >
            <span
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.16em",
                textTransform: "uppercase",
                color: ACCENT,
              }}
            >
              {String(idx + 1).padStart(2, "0")} — {c.who}
            </span>
            <span
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                border: "1px solid",
                padding: "5px 10px",
                ...STATUS_STYLE[c.status],
              }}
            >
              {c.status}
            </span>
          </div>

          <h2
            data-reveal="1"
            style={{
              fontSize: "clamp(30px,3.8vw,46px)",
              fontWeight: 800,
              letterSpacing: "-0.02em",
              lineHeight: 1.08,
              margin: "0 0 40px",
              maxWidth: 940,
            }}
          >
            {c.headline}
          </h2>

          <div
            data-cols
            data-reveal="2"
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 64,
              alignItems: "start",
            }}
          >
            <div>
              <div
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  letterSpacing: "0.14em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                  margin: "0 0 12px",
                }}
              >
                Today
              </div>
              <p
                style={{
                  fontSize: 18,
                  lineHeight: 1.55,
                  margin: "0 0 32px",
                  color: "rgba(32,30,29,0.78)",
                }}
              >
                {c.today}
              </p>

              <div
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  letterSpacing: "0.14em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                  margin: "0 0 12px",
                }}
              >
                The brief they write
              </div>
              <div
                style={{
                  border: `2px solid ${INK}`,
                  background: "#eae9e9",
                  padding: "18px 20px",
                  fontFamily: "var(--font-mono)",
                  fontSize: 15,
                  lineHeight: 1.5,
                }}
              >
                {c.brief}
              </div>
            </div>

            <div>
              <div
                style={{
                  fontSize: 13,
                  fontWeight: 800,
                  letterSpacing: "0.14em",
                  textTransform: "uppercase",
                  color: "rgba(32,30,29,0.5)",
                  margin: "0 0 4px",
                }}
              >
                What comes back
              </div>
              <div style={{ display: "flex", flexDirection: "column", margin: "0 0 32px" }}>
                {c.returns.map((r, i) => (
                  <div
                    key={r}
                    style={{
                      display: "flex",
                      gap: 14,
                      alignItems: "baseline",
                      padding: "13px 0",
                      borderTop: "1px solid rgba(32,30,29,0.25)",
                      ...(i === c.returns.length - 1
                        ? { borderBottom: "1px solid rgba(32,30,29,0.25)" }
                        : null),
                    }}
                  >
                    <span style={{ color: ACCENT, fontSize: 14, fontWeight: 800 }}>▸</span>
                    <span style={{ fontSize: 16.5, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>
                      {r}
                    </span>
                  </div>
                ))}
              </div>

              <div
                style={{
                  border: `2px solid ${ACCENT}`,
                  background: "#fff2ef",
                  padding: "22px 24px",
                }}
              >
                <div
                  style={{
                    fontSize: 12,
                    fontWeight: 800,
                    letterSpacing: "0.14em",
                    textTransform: "uppercase",
                    color: ACCENT,
                    margin: "0 0 10px",
                  }}
                >
                  And then, months later
                </div>
                <p style={{ fontSize: 17, lineHeight: 1.55, margin: 0, color: "rgba(32,30,29,0.85)" }}>
                  {c.months}
                </p>
              </div>
            </div>
          </div>

          {c.caveat && (
            <p
              data-reveal="0"
              style={{
                fontSize: 16.5,
                lineHeight: 1.55,
                margin: "40px 0 0",
                maxWidth: 900,
                paddingLeft: 20,
                borderLeft: "2px solid rgba(32,30,29,0.3)",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              <b style={{ fontWeight: 800, color: "rgba(32,30,29,0.8)" }}>Why not yet — </b>
              {c.caveat}
            </p>
          )}
        </Section>
      ))}

      <Section
        id="ask"
        label="Design partners"
        rule
        background={ACCENT}
        color="#f3f2f2"
        padding="clamp(64px,9vw,100px) clamp(20px,4.5vw,32px)"
      >
        <h2
          data-reveal="1"
          style={{
            fontSize: "clamp(32px,4.6vw,56px)",
            fontWeight: 800,
            letterSpacing: "-0.02em",
            lineHeight: 1.05,
            margin: "0 0 24px",
            maxWidth: 940,
          }}
        >
          None of these is quite you?
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 20,
            lineHeight: 1.5,
            margin: "0 0 40px",
            maxWidth: 660,
            color: "rgba(243,242,242,0.85)",
          }}
        >
          Write us the paragraph anyway. We will build the brief by hand and send it back — and the
          hundred paragraphs we collect this way are the only asset this company actually needs
          right now.
        </p>
        <Link
          data-reveal="3"
          href={routes.waitlist}
          className="btn btn-ink"
          style={{ fontSize: 16, padding: "15px 28px" }}
        >
          {CTA_LABEL}
        </Link>
      </Section>

      <NextPageLink href={routes.company} label="Company" />
    </>
  );
}
