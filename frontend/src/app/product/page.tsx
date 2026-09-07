import type { Metadata } from "next";
import { Kicker, Section } from "@/components/Section";
import { ProductSourceGraph } from "@/components/SourceGraph";
import { NextPageLink } from "@/components/NextPageLink";
import { ProductPlanBars } from "@/components/ProductPlanBars";
import { ProductSystemTrace } from "@/components/ProductSystemTrace";
import { routes, pageMetadata } from "@/lib/site";

const ACCENT = "#ec3013";
const INK = "#201e1d";

export const metadata: Metadata = pageMetadata({
  title: "Product",
  description:
    "Cost and expected coverage before execution; strategy changes until the criteria are met — or an honest account of why they can't be.",
  path: "/product",
});

const H2: React.CSSProperties = {
  fontSize: "clamp(34px,4.5vw,54px)",
  fontWeight: 800,
  letterSpacing: "-0.02em",
  lineHeight: 1.06,
};

/** The old way: a fixed chain of steps, drawn as three flat boxes. */
const OLD_BOX: React.CSSProperties = {
  border: "1px solid rgba(32,30,29,0.35)",
  padding: "12px 18px",
  fontSize: 16,
  fontWeight: 600,
  color: "rgba(32,30,29,0.6)",
};

const OLD_ARROW: React.CSSProperties = {
  fontSize: 15,
  color: "rgba(32,30,29,0.45)",
  paddingLeft: 18,
};

const NEW_BOX: React.CSSProperties = {
  border: `2px solid ${INK}`,
  padding: "12px 18px",
  fontSize: 16,
};

const NON_NEGOTIABLES = [
  "Provenance is part of the record, not a log.",
  "Confidence is computed from corroboration — never asserted by a model.",
  "Licence terms are checked in code, at acquisition and at delivery.",
  "Budgets are hard ceilings — nothing spends past your approval.",
  "Every run is replayable — auditable end to end.",
  "“Could not obtain X, because Y” is an output type, not an exception.",
];

const NOT_A = [
  {
    term: "Not a database.",
    body: "We don't aim to own data — we aim to know how to reach it, and to be the layer that reaches it well.",
  },
  {
    term: "Not a scraper.",
    body: "Scraping is one acquisition method among many, and usually not the first we reach for.",
  },
  {
    term: "Not a workflow builder.",
    body: "No canvas of nodes to wire up. If you have to design the pipeline, we've failed at the core premise.",
  },
  {
    term: "Not a general-purpose agent.",
    body: "Phiuto does one thing: acquire external data against an objective. It does not write your emails.",
  },
  {
    term: "Not a model company.",
    body: "The model is a component. The intelligence is in source knowledge, strategy selection and evaluation.",
  },
  {
    term: "Not a replacement for the analyst.",
    body: "Phiuto assembles and verifies the information; the human decides.",
  },
];

const QUESTIONS = [
  {
    q: "Isn't this just scraping?",
    a: "Scraping is one method and usually not the first. The product is strategy selection and completion measurement.",
  },
  {
    q: "How do you know the data is right?",
    a: "Confidence is computed from independent corroboration, not asserted, with provenance on every material field. We'd rather return 82% with a gap report than 100% that's quietly wrong.",
  },
  {
    q: "Won't the AI labs just do this?",
    a: "Models improve reasoning, not access. Licences, credentials, source behaviour, entity resolution and verification are accumulated operational assets.",
  },
  {
    q: "What happens when a goal can't be completed?",
    a: "Phiuto says so: what it could not obtain, why, and what it would cost to close the gap. A system that can only succeed will fabricate.",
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
          A pipeline that builds itself around your goal.
        </h1>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: 0,
            maxWidth: 760,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Cost and expected coverage before execution; strategy changes until the criteria are met
          — or an honest account of why they can&apos;t be.
        </p>
      </Section>

      {/* ── Plan Mode ──────────────────────────────────────────────────── */}
      <Section id="plan" label="Plan Mode">
        <Kicker>Plan Mode</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 900 }}>
          See the cost before it is spent.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 760,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Phiuto weighs acquisition strategies across public, customer-connected and commercial
          sources — scored on coverage, quality, freshness, cost, speed, access and licensing. It
          picks the best strategy for your objective, not the most complete one available: a fast
          directional answer should not be sold a €300 path.
        </p>

        <ProductPlanBars />

        <p
          data-reveal="0"
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "56px 0 0",
            maxWidth: 860,
          }}
        >
          If a goal needs paid access, a credential or a licence decision, Phiuto asks rather than
          assuming.
        </p>
      </Section>

      {/* ── Why it's different ─────────────────────────────────────────── */}
      <Section id="idea" label="Why it's different">
        <Kicker>Why it&apos;s different</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 56px" }}>
          Goal-driven, not workflow-driven.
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
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "rgba(32,30,29,0.55)",
                margin: "0 0 8px",
              }}
            >
              Traditional automation
            </div>
            <div style={OLD_BOX}>Input</div>
            <div style={OLD_ARROW}>↓</div>
            <div style={OLD_BOX}>Step 1 → Step 2 → Step 3</div>
            <div style={OLD_ARROW}>↓</div>
            <div style={OLD_BOX}>Done</div>
            <p
              style={{
                fontSize: 17,
                lineHeight: 1.5,
                margin: "16px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              The pipeline is defined in advance. It stops when the steps are done — whether or not
              you got what you needed.
            </p>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div
              style={{
                fontSize: 14,
                fontWeight: 800,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: ACCENT,
                margin: "0 0 8px",
              }}
            >
              Phiuto
            </div>
            <div style={NEW_BOX}>
              <b style={{ fontWeight: 800 }}>Goal</b> — “Find 500 European manufacturers that meet
              these requirements.”
            </div>
            <div style={OLD_ARROW}>↓</div>
            <div style={{ ...NEW_BOX, fontWeight: 800 }}>Plan → Execute → Evaluate</div>
            <div style={OLD_ARROW}>↓</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div style={{ border: `2px solid ${INK}`, padding: "12px 16px", fontSize: 15.5 }}>
                <b style={{ fontWeight: 800 }}>Achieved?</b> Verify → deliver
              </div>
              <div
                style={{
                  border: `2px solid ${ACCENT}`,
                  color: "#ae1800",
                  padding: "12px 16px",
                  fontSize: 15.5,
                }}
              >
                <b style={{ fontWeight: 800 }}>Not yet?</b> Re-plan → execute again ↺
              </div>
            </div>
            <p
              style={{
                fontSize: 17,
                lineHeight: 1.5,
                margin: "16px 0 0",
                color: "rgba(32,30,29,0.62)",
              }}
            >
              The pipeline is constructed around the objective. It stops when the objective is
              satisfied — or is shown to be unattainable, and says so.
            </p>
          </div>
        </div>

        <div style={{ height: 2, background: "rgba(32,30,29,0.4)", margin: "64px 0 28px" }} />
        <p
          data-reveal="0"
          style={{ fontSize: 30, fontWeight: 800, letterSpacing: "-0.01em", lineHeight: 1.25, margin: 0 }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>
            Traditional automation executes a workflow.
          </span>{" "}
          <span style={{ color: ACCENT }}>Phiuto pursues an objective.</span>
        </p>
      </Section>

      {/* ── The system ─────────────────────────────────────────────────── */}
      <Section id="system" label="The system">
        <Kicker>The system</Kicker>
        <h2 data-reveal="1" style={{ ...H2, margin: "0 0 20px", maxWidth: 860 }}>
          A completed goal is not one API call.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 19,
            lineHeight: 1.55,
            margin: "0 0 56px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Between your objective and a verified answer sits a coordinated system of specialised
          components — each one a real engineering problem. The agents are not the product; the
          system that drives them toward the objective, and can prove how it got there, is.
        </p>

        <ProductSystemTrace />

        <div
          data-reveal="0"
          style={{
            fontSize: 14,
            fontWeight: 800,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: "rgba(32,30,29,0.55)",
            margin: "72px 0 8px",
          }}
        >
          Non-negotiables — enforced in code
        </div>
        <div
          data-cols
          data-reveal="1"
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            columnGap: 64,
            maxWidth: 1080,
          }}
        >
          {NON_NEGOTIABLES.map((rule, i) => (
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
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: "-0.01em",
            lineHeight: 1.35,
            margin: "56px 0 0",
            maxWidth: 900,
          }}
        >
          <span style={{ color: "rgba(32,30,29,0.62)" }}>The models are rented.</span> The source
          intelligence, the entity graph and the evaluation data are ours — and they compound with
          every run.
        </p>
      </Section>

      {/* ── In depth ───────────────────────────────────────────────────── */}
      <Section id="graph" label="The source graph">
        <Kicker>The source graph</Kicker>
        <h2 data-reveal="1" style={{ ...H2, maxWidth: 900 }}>
          The world&#39;s data, as a territory our agents navigate.
        </h2>
        <p
          data-reveal="2"
          style={{
            fontSize: 18,
            lineHeight: 1.55,
            margin: "0 0 40px",
            maxWidth: 800,
            color: "rgba(32,30,29,0.75)",
          }}
        >
          Every source we&#39;ve ever touched — registries, APIs, filings, sites — is a node in a
          graph, connected by what links to what. Agents traverse it in parallel: reaching a node
          probes it, a hit turns it red and opens its neighbours, a dead end is recorded so no
          agent wastes time there again. The graph is live below.
        </p>
        <ProductSourceGraph />
        <p
          data-reveal="0"
          style={{
            fontSize: 15,
            lineHeight: 1.55,
            color: "rgba(32,30,29,0.62)",
            margin: "20px 0 0",
            maxWidth: 800,
          }}
        >
          Every traversal leaves the graph smarter: which sources answer, what they cost, where
          they fail. That map is the asset no competitor can copy by calling the same APIs.
        </p>
      </Section>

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
            maxWidth: 700,
            color: "rgba(32,30,29,0.62)",
          }}
        >
          The core is above. The rest is here — positioning, trust, pricing — for whoever is looking
          for it.
        </p>

        <div style={{ display: "flex", flexDirection: "column", maxWidth: 980 }}>
          <Disclosure title="What Phiuto is not" first>
            <div
              style={{
                padding: "4px 0 32px",
                display: "flex",
                flexDirection: "column",
                gap: 14,
                maxWidth: 860,
              }}
            >
              {NOT_A.map((n) => (
                <p key={n.term} style={PANEL_P}>
                  <b style={STRONG}>{n.term}</b> {n.body}
                </p>
              ))}
            </div>
          </Disclosure>

          <Disclosure title="Trust, provenance and licensing">
            <div style={{ padding: "4px 0 32px", maxWidth: 860 }}>
              <p style={{ ...PANEL_P, margin: "0 0 16px" }}>
                For every material result, Phiuto can expose its <b style={STRONG}>source</b>,{" "}
                <b style={STRONG}>retrieval time</b>, <b style={STRONG}>transformation history</b>,{" "}
                <b style={STRONG}>verification</b>, <b style={STRONG}>confidence</b> — and its{" "}
                <b style={STRONG}>limitations</b>: what remains uncertain or unobtainable.
              </p>
              <p style={{ ...PANEL_P, margin: "0 0 16px" }}>
                Licence terms are enforced in code: retention, redistribution and rate limits are
                attributes of each source, checked at acquisition and at delivery. Budgets are hard
                ceilings — no goal spends past its authorised limit without a checkpoint.
              </p>
              <p style={PANEL_P}>
                The goal isn&apos;t to pretend data is perfect. The goal is to make data — and its
                uncertainty — transparent. In procurement and financial contexts, an unsourced
                number is unusable regardless of whether it&apos;s correct.
              </p>
            </div>
          </Disclosure>

          <Disclosure title="How pricing works">
            <div style={{ padding: "4px 0 32px", maxWidth: 860 }}>
              <p style={{ ...PANEL_P, margin: "0 0 16px" }}>
                <b style={STRONG}>Priced per completed goal where possible</b> — it matches the
                product&apos;s own unit of execution, and it&apos;s the only pricing you can
                evaluate before spending. Plan Mode shows estimated cost and expected coverage
                before execution.
              </p>
              <p style={PANEL_P}>
                Four layers, sequenced: <b style={STRONG}>SaaS</b> for teams through a focused
                workflow · <b style={STRONG}>usage</b> per completed goal · a{" "}
                <b style={STRONG}>developer API</b> for applications and AI agents ·{" "}
                <b style={STRONG}>enterprise infrastructure</b> for high-volume acquisition. Land
                with workflows; expand into infrastructure.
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
                maxWidth: 860,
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

      <NextPageLink href={routes.company} label="Company" />
    </>
  );
}
