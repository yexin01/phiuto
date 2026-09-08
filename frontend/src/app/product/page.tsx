import type { Metadata } from "next";
import { ContactStates } from "@/components/ContactStates";
import { Kicker, Section } from "@/components/Section";
import { MonitorTrace } from "@/components/MonitorTrace";
import { NextPageLink } from "@/components/NextPageLink";
import { ProductSourceGraph } from "@/components/SourceGraph";
import { INTEGRATIONS, NOT_TOUCHED, SOURCES } from "@/lib/content";
import { routes, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const DEEP = "#ae1800";

export const metadata: Metadata = pageMetadata({
  title: "Product",
  description:
    "How the sales lead platform works: a saved brief that keeps running, named companies, the person who decides, an address with a state rather than a checkmark, and a dated reason to write — and we tell you when any of it changes, for as long as you keep the account.",
  path: "/product",
});

const H2: React.CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
};

/** What the send engine refuses to do. Leading with the refusals is the point. */
const REFUSALS = [
  "We will not start a sequence until SPF, DKIM, DMARC and PTR resolve on your domain.",
  "We cap your daily volume, and you cannot raise the cap in week one.",
  "The first message goes out with no tracking pixel, and we do not show you open rates.",
  "One-click unsubscribe and a postal address are injected on every send and cannot be removed.",
  "Every first touch needs your approval until the account has sent 200 messages.",
  "Germany, Austria, Italy and Spain require prior consent for B2B cold email. We block. We do not warn.",
];

const NOT_A = [
  {
    term: "Not a database.",
    body: "We do not sell you access to rows. Rows are the thing that rots — the whole product is the part that happens after the row is wrong.",
  },
  {
    term: "Not a sequencer.",
    body: "We do not meter emails per month, and if you already own Instantly or Smartlead we will hand the monitored list to it rather than make you migrate.",
  },
  {
    term: "Not an AI SDR.",
    body: "Nothing writes and sends on your behalf unsupervised. The model drafts; the model never asserts; every claim in a draft is footnoted to a stored fact with a timestamp.",
  },
  {
    term: "Not a table builder.",
    body: "No canvas of enrichment columns to wire up. If you need a GTM engineer to operate it, we have failed at the premise.",
  },
  {
    term: "Not a LinkedIn tool.",
    body: "No extension, no session cookie, no connection requests, no InMail. A tool built on a platform that can switch it off is not infrastructure.",
  },
  {
    term: "Not a lead-generation agency.",
    body: "Nobody here writes your emails or books your meetings for you. You get the leads, the evidence behind each one and the machinery to reach them — the judgement stays yours, which is also why there is no monthly retainer.",
  },
  {
    term: "Not a replacement for you.",
    body: "It decides who is worth writing to and why today. You decide what to say.",
  },
];

const QUESTIONS = [
  {
    q: "Why are the lists so small?",
    a: "Because the industry’s own data says small lists work and large ones do not — Saleshandy measured 15–20% reply rates under 200 prospects against 8% at 500–1,000, across 53.1 million emails. Small lists are also the only lists that fit inside real mailbox limits.",
  },
  {
    q: "Where does the contact data come from, if not LinkedIn?",
    a: "Company websites, registries, public ATS job boards and press — read logged out — then a provider waterfall for the address itself, charged only when one matches. The person’s identity comes from public evidence we can cite back to you per field.",
  },
  {
    q: "What happens when you cannot find something?",
    a: "You get the gap rather than a guess. An address with no answer is marked unknown; a person we cannot resolve stays unresolved; a company with no qualifying event gets no invented one. The projected bounce is computed from that mix and shown before you export.",
  },
  {
    q: "Is this legal?",
    a: "That question has three separate layers and any vendor answering it in one sentence is selling you something. Holding the data, sending to it, and the platform terms you touched to get it are different questions with different answers per country. What we can tell you is architectural: we collect logged out, we store provenance per field, retention expires on a clock that does not restart on refresh, and the send engine hard-blocks the countries that require prior consent.",
  },
  {
    q: "What if you get acquired or shut down?",
    a: "Continuous export is default-on and free, and you keep every record you pulled after you cancel, in writing. This is not hypothetical: in this category Proxycurl shut its API after LinkedIn sued, Persana sunset with a 30-day export window and then deleted what was left, and several signal vendors were acquired inside a year. That is the market this is being built in.",
  },
];

const SUMMARY: React.CSSProperties = {
  display: "flex",
  alignItems: "baseline",
  justifyContent: "space-between",
  gap: 24,
  padding: "22px 0",
  cursor: "pointer",
  listStyle: "none",
  fontSize: 20,
  fontWeight: 800,
};

const PANEL_P: React.CSSProperties = {
  fontSize: 16.5,
  lineHeight: 1.55,
  margin: 0,
  color: "rgba(32,30,29,0.8)",
};

const STRONG: React.CSSProperties = { fontWeight: 800, color: INK };

function Disclosure({
  title,
  first = false,
  last = false,
  children,
}: {
  title: string;
  first?: boolean;
  last?: boolean;
  children: React.ReactNode;
}) {
  return (
    <details
      style={{
        borderTop: first ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
        ...(last ? { borderBottom: "2px solid rgba(32,30,29,0.4)" } : null),
      }}
    >
      <summary className="link-accent-hover" style={SUMMARY}>
        <span>{title}</span>
        <span style={{ color: ACCENT, fontSize: 22 }}>+</span>
      </summary>
      {children}
    </details>
  );
}

export default function ProductPage() {
  return (
    <>
      {/* ── Product intro ──────────────────────────────────────────────── */}
      <Section
        label="Product intro"
        rule={false}
        padding="clamp(48px,7vw,84px) clamp(20px,4.5vw,32px) clamp(40px,6vw,72px)"
      >
        <Kicker>Product</Kicker>
        <h1
          data-reveal="1"
          style={{
            fontSize: "clamp(38px,5vw,64px)",
            fontWeight: 800,
            letterSpacing: "-0.025em",
            lineHeight: 1.03,
            margin: "0 0 20px",
            maxWidth: 960,
          }}
        >
          Sales leads that are searched for, not looked up.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 780,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          How a description of your buyer becomes a plan, how a plan becomes named leads, why an
          address carries a state instead of a checkmark, what the send engine refuses to do, and
          where every field came from.
        </p>
      </Section>

      {/* ── The brief ──────────────────────────────────────────────────── */}
      <Section id="brief" label="The brief">
        <Kicker>The brief</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          Your ICP as an object you can edit — not a prompt you retype.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 32px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          We read your site, work out what you sell and who signs for it, and hand back a reviewable
          brief: the segment, the size band, the geography, the trigger conditions, and eight to
          twelve named example companies — each with the sentence that made it match. You correct it
          in plain English. Every rejection teaches it.
        </p>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 40px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Then it is saved, and it keeps running on its own schedule. That distinction is the whole
          product: a stored row ages from the day it was written, a brief does not. Everything below
          hangs off it.
        </p>
        <div
          data-cols
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr auto 1fr",
            alignItems: "stretch",
            maxWidth: 1080,
            gap: 0,
          }}
        >
          <div
            style={{
              border: "1px solid rgba(32,30,29,0.4)",
              padding: "26px 30px",
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
            }}
          >
            <div
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.5)",
                margin: "0 0 12px",
              }}
            >
              A database
            </div>
            <div
              style={{
                fontSize: "clamp(34px,3.6vw,50px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1,
                color: "rgba(32,30,29,0.5)",
              }}
            >
              Ages
            </div>
            <p style={{ fontSize: 15, lineHeight: 1.5, color: "rgba(32,30,29,0.6)", margin: "12px 0 0" }}>
              You get rows. General ones, sold to everyone near you, and less correct every day
              after the day they were written.
            </p>
          </div>

          <div data-hide-sm style={{ display: "flex", alignItems: "center", padding: "0 20px" }}>
            <span style={{ fontSize: 30, fontWeight: 800, color: ACCENT }}>→</span>
          </div>

          <div
            style={{
              border: `2px solid ${ACCENT}`,
              background: "#fff2ef",
              padding: "26px 30px",
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
            }}
          >
            <div
              style={{
                fontSize: 12,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: ACCENT,
                margin: "0 0 12px",
              }}
            >
              A brief
            </div>
            <div
              style={{
                fontSize: "clamp(34px,3.6vw,50px)",
                fontWeight: 800,
                letterSpacing: "-0.02em",
                lineHeight: 1,
              }}
            >
              Keeps running
            </div>
            <p style={{ fontSize: 15, lineHeight: 1.5, color: "rgba(32,30,29,0.7)", margin: "12px 0 0" }}>
              You get a diff — who moved, which company entered, what expired. Never the same rows
              re-rendered.
            </p>
          </div>
        </div>
      </Section>

      {/* ── The system, as a trace ─────────────────────────────────────── */}
      <Section id="system" label="The system">
        <Kicker>The system</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 880 }}>
          The same brief, nineteen weeks apart.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 820,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Run one builds the list. Run two is a diff: two companies you have never seen entered the
          brief, one employment edge changed, and a person who now works somewhere else arrives back
          at the top of the queue with her history attached. Watch the second run — the first is
          what everyone else sells.
        </p>

        <MonitorTrace />

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "56px 0 0",
            maxWidth: 940,
          }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>
            The identity key is the person, never the work email.
          </span>{" "}
          Change the key and you cannot detect that anyone moved — which is why nobody built this
          into a contact database.
        </p>
      </Section>

      {/* ── Contact states ─────────────────────────────────────────────── */}
      <Section id="contact" label="Contact states">
        <Kicker>The address</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 880 }}>
          “Verified” is not a yes or a no.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          A catch-all mail server accepts delivery for every possible address at the domain, so a
          verifier receives no rejection signal and structurally cannot know whether the mailbox
          exists. Publishing that as <b style={STRONG}>verified: true</b> is the lie the category
          tells. You get the state, in the app and in the export.
        </p>

        <ContactStates />
      </Section>

      {/* ── Sending ────────────────────────────────────────────────────── */}
      <Section id="sending" label="Sending">
        <Kicker>Sending</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 880 }}>
          What the send engine refuses to do.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 48px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          You connect your own mailbox. We do not run a shared sending pool and we do not operate a
          warmup network. Everything below is enforced, not configurable.
        </p>

        <div data-reveal="3" style={{ display: "flex", flexDirection: "column", maxWidth: 1000 }}>
          {REFUSALS.map((r, i) => (
            <div
              key={r}
              style={{
                display: "flex",
                gap: 18,
                alignItems: "baseline",
                padding: "16px 0",
                borderTop:
                  i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                ...(i === REFUSALS.length - 1
                  ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                  : null),
              }}
            >
              <span style={{ fontSize: 15, fontWeight: 800, color: ACCENT }}>
                {String(i + 1).padStart(2, "0")}
              </span>
              <span style={{ fontSize: 17.5, lineHeight: 1.5, color: "rgba(32,30,29,0.82)" }}>
                {r}
              </span>
            </div>
          ))}
        </div>

        <figure
          data-reveal="0"
          style={{
            margin: "48px 0 0",
            borderLeft: `2px solid ${ACCENT}`,
            padding: "6px 0 6px 24px",
            maxWidth: 860,
          }}
        >
          <blockquote style={{ margin: 0, fontSize: 26, fontWeight: 800, lineHeight: 1.3 }}>
            “…isn’t suited to accommodate bulk-mailing scenarios.”
          </blockquote>
          <figcaption
            style={{
              fontSize: 13,
              fontWeight: 700,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: "rgba(32,30,29,0.5)",
              marginTop: 10,
            }}
          >
            Microsoft, about Exchange Online
          </figcaption>
        </figure>

        <p
          data-reveal="0"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "32px 0 0",
            maxWidth: 860,
            color: "rgba(32,30,29,0.8)",
          }}
        >
          Google publishes a 0.3% spam-complaint ceiling and no bounce threshold at all — the 2% and
          5% figures quoted at you elsewhere are vendor folklore. New and trial domains are capped at 500
          sends a day, and the cap only rises once the domain has cumulatively paid $100 — which
          can take up to 75 days to take effect. Which is the real reason we build
          lists of two hundred: small lists are the only ones that fit inside the limits, and they
          happen to be the ones that get replies.
        </p>
      </Section>

      {/* ── Where the data comes from ──────────────────────────────────── */}
      <Section id="sources" label="Where the data comes from">
        <Kicker>Where the data comes from</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          Named sources. And a longer list of what we refuse to touch.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 32px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Specific, checkable and unglamorous: {SOURCES.join(", ")}. All read logged out, all
          timestamped, and every field carries where it came from, how, and when.
        </p>

        <ProductSourceGraph />

        <div
          data-reveal="0"
          style={{
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: DEEP,
            margin: "64px 0 8px",
          }}
        >
          What we do not touch — and the specific way each one kills a company
        </div>
        <div style={{ display: "flex", flexDirection: "column", maxWidth: 1000 }}>
          {NOT_TOUCHED.map((n, i) => (
            <div
              key={n.thing}
              data-stack-sm
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(220px,340px) 1fr",
                gap: 28,
                alignItems: "baseline",
                padding: "20px 0",
                borderTop:
                  i === 0 ? "2px solid rgba(32,30,29,0.4)" : "1px solid rgba(32,30,29,0.25)",
                ...(i === NOT_TOUCHED.length - 1
                  ? { borderBottom: "2px solid rgba(32,30,29,0.4)" }
                  : null),
              }}
            >
              <span style={{ fontSize: 18, fontWeight: 800, lineHeight: 1.3 }}>{n.thing}</span>
              <span style={{ fontSize: 16.5, lineHeight: 1.55, color: "rgba(32,30,29,0.75)" }}>
                {n.because}
              </span>
            </div>
          ))}
        </div>

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "48px 0 0",
            maxWidth: 900,
          }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>Being late has one advantage.</span> We
          watched what happened to the people who went first.
        </p>
      </Section>

      {/* ── Compliance as capability ───────────────────────────────────── */}
      <Section id="compliance" label="Compliance">
        <Kicker>Compliance</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          We will not write “GDPR compliant” on this page.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 20px",
            maxWidth: 840,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          It is not a certification, and it collapses three separate questions — whether we may hold
          the data, whether you may send to it, and whose terms were touched to get it — into one
          adjective. Here is what the system actually does instead.
        </p>
        <div
          data-cols
          data-reveal="3"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            columnGap: 64,
            maxWidth: 1080,
            margin: "32px 0 0",
          }}
        >
          {[
            "Provenance is per field, not per record — source, method, and the time it was collected.",
            "Article 14 notice goes out at ingestion, in the recipient’s language, not four years late and not only in English.",
            "Retention expires on a clock that does not restart when we refresh the record.",
            "Opt-outs are stored as salted hashes, so they outlive the record they suppress and survive a re-collection.",
            "The send engine knows the country and hard-blocks the ones that require prior consent.",
            "A lawful basis to hold data is not permission to send it. Any vendor conflating those is describing the wrong layer.",
          ].map((rule, i) => (
            <div
              key={rule}
              style={{
                display: "flex",
                gap: 16,
                alignItems: "baseline",
                padding: "14px 0",
                borderTop: "1px solid rgba(32,30,29,0.25)",
              }}
            >
              <span style={{ fontSize: 13, fontWeight: 800, color: ACCENT }}>
                {String(i + 1).padStart(2, "0")}
              </span>
              <span style={{ fontSize: 16, lineHeight: 1.5, color: "rgba(32,30,29,0.8)" }}>
                {rule}
              </span>
            </div>
          ))}
        </div>
        <p
          data-reveal="0"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "40px 0 0",
            maxWidth: 880,
            color: "rgba(32,30,29,0.8)",
          }}
        >
          Why this is a product decision and not a legal footnote: in December 2024 the French
          regulator fined Kaspr €240,000 over a LinkedIn-harvesting extension — and in March 2026 it
          closed the injunction because Kaspr had chosen to delete its database and stop collecting
          altogether. The risk in this category is not a fine you can budget for. It is an order
          that deletes the asset.
        </p>
      </Section>

      {/* ── In depth ───────────────────────────────────────────────────── */}
      <Section id="depth" label="In depth">
        <Kicker>In depth</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px" }}>
          If you want the detail.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.5,
            margin: "0 0 48px",
            maxWidth: 720,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          The core is above. The rest is here — boundaries, integrations, objections — for whoever
          is looking for it.
        </p>

        <div style={{ display: "flex", flexDirection: "column", maxWidth: 980 }}>
          <Disclosure title="What Phiuto is not" first>
            <div
              style={{
                padding: "4px 0 32px",
                display: "flex",
                flexDirection: "column",
                gap: 14,
                maxWidth: 880,
              }}
            >
              {NOT_A.map((n) => (
                <p key={n.term} style={PANEL_P}>
                  <b style={STRONG}>{n.term}</b> {n.body}
                </p>
              ))}
            </div>
          </Disclosure>

          <Disclosure title="Integrations, and when each one lands">
            <div style={{ padding: "4px 0 32px", maxWidth: 880 }}>
              <p style={{ ...PANEL_P, margin: "0 0 20px" }}>
                No logo grid. A logo grid from a company with no customers is borrowed credibility —
                here is the order things are actually built in, and what is honestly not there yet.
              </p>
              {INTEGRATIONS.map((t) => (
                <div
                  key={t.tier}
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    gap: "8px 24px",
                    alignItems: "baseline",
                    padding: "14px 0",
                    borderTop: "1px solid rgba(32,30,29,0.25)",
                  }}
                >
                  <span
                    style={{
                      fontSize: 13,
                      fontWeight: 800,
                      letterSpacing: "0.1em",
                      textTransform: "uppercase",
                      color: ACCENT,
                      minWidth: 130,
                    }}
                  >
                    {t.tier}
                  </span>
                  <span style={{ fontSize: 16.5, flex: 1, minWidth: "min(280px,100%)" }}>
                    {t.items.join(" · ")}
                    {t.when && (
                      <span style={{ color: "rgba(32,30,29,0.5)" }}> — {t.when}</span>
                    )}
                  </span>
                </div>
              ))}
              <p style={{ ...PANEL_P, margin: "20px 0 0" }}>
                Plus webhooks and a read/write REST API from day one, and an MCP server so it writes
                into whatever agent you already use. If you already own a sending stack, we hand the
                monitored list to it rather than force a migration.
              </p>
            </div>
          </Disclosure>

          <Disclosure title="Questions we get" last>
            <div
              style={{
                padding: "4px 0 32px",
                display: "flex",
                flexDirection: "column",
                gap: 20,
                maxWidth: 880,
              }}
            >
              {QUESTIONS.map((item) => (
                <div key={item.q}>
                  <p style={{ fontSize: 17, fontWeight: 800, margin: "0 0 6px" }}>{item.q}</p>
                  <p style={PANEL_P}>{item.a}</p>
                </div>
              ))}
            </div>
          </Disclosure>
        </div>
      </Section>

      <NextPageLink href={routes.useCases} label="Use cases" />
    </>
  );
}
