import { Kicker, Section } from "@/components/Section";
import { ACCENT, ink } from "@/lib/tokens";

/**
 * The questions a seller asks before anything else, answered from the authority
 * docs (`identity/01`, `02`, `04`) and no further. Where the honest answer is
 * "not yet", it says so — `identity/01`'s voice rule: never imply access,
 * data or consent we do not have.
 *
 * Kept in this file, not `lib/content.ts`: copy lives in the component that
 * renders it.
 */
const ITEMS: { q: string; a: string }[] = [
  {
    q: "Is this a contact database?",
    a: "No. There is no pre-built list with a search box. For your goal, Phiuto finds the people who fit and shows the sources behind each one.",
  },
  {
    q: "Where does the data come from — and is it allowed?",
    a: "Public sources — company registers, websites, press, filings, job posts and published reports — plus anything you upload from your own records, which Phiuto handles as your processor. Your connected tools and paid data come later, and only if you switch them on. Professional profiles are read only to confirm and date a role already found elsewhere, within platform terms, never to discover people. Nothing from behind a login, and nothing a person has not made publicly and professionally visible. Each personal field is designed to carry a recorded lawful basis, with retention and erasure designed in. That is the design, not a certification: we are early.",
  },
  {
    q: "Will it send emails or messages for me?",
    a: "No. Phiuto has no send button. It drafts a fact-based opener that you rewrite; you decide whether, when and how to have the conversation.",
  },
  {
    q: "What if it cannot find the person?",
    a: "It says so. A company that fits but has no publicly identifiable decision-maker is delivered as a gap and counted separately, not dropped and not guessed at. The same goes for a person with no published work contact route: Phiuto never guesses an address.",
  },
  {
    q: "Does it plug into my CRM?",
    a: "Not yet. The deliverable is a pipeline view, a sheet or JSON. Two-way CRM sync (HubSpot, Pipedrive) comes in a later phase, and the export view on the home page shows the shape it takes. We will not say it exists before it does.",
  },
  {
    q: "What does it cost?",
    a: "Pricing is not set yet. What is designed: Plan Mode shows the expected yield and cost before anything is spent, budgets are hard ceilings, and nothing is priced per record or per message sent, because both reward padding the list. The calculator on the home page works out the price to beat for your own team.",
  },
  {
    q: "How is it different from an AI SDR?",
    a: "An AI SDR automates the sending. Phiuto competes on whether the list was right in the first place, and leaves the sending, and the conversation, to you.",
  },
  {
    q: "Where does it work?",
    a: "Sweden first, any sector, built for small B2B teams. The Nordics come next, then wider Europe. Outside Sweden the brief builder above still gives you a plan; Phiuto's first runs are in Sweden.",
  },
];

/**
 * Objection handling as plain `<details>`: keyboard-operable and readable with
 * no JavaScript, prerendered like everything else, and it needs no
 * reduced-motion handling because nothing animates. The +/– marker is drawn by
 * `.faq-item` in `globals.css`.
 */
export function Faq() {
  return (
    <Section id="faq" label="Questions">
      <Kicker>Questions</Kicker>
      <h2
        data-reveal="1"
        style={{
          fontSize: "clamp(34px,4.5vw,54px)",
          fontWeight: 800,
          letterSpacing: "-0.02em",
          lineHeight: 1.06,
          margin: "0 0 20px",
          maxWidth: 860,
        }}
      >
        What sellers ask first.
      </h2>
      <p
        data-reveal="2"
        style={{ fontSize: 19, lineHeight: 1.55, margin: "0 0 48px", maxWidth: 720, color: ink(0.75) }}
      >
        Plain answers, including the ones that start with &ldquo;not yet&rdquo;.
      </p>

      <div data-reveal="3" style={{ maxWidth: 880 }}>
        {ITEMS.map((it, i) => (
          <details
            key={it.q}
            className="faq-item"
            style={{
              borderTop: i === 0 ? `2px solid ${ink(0.4)}` : `1px solid ${ink(0.25)}`,
              ...(i === ITEMS.length - 1 ? { borderBottom: `2px solid ${ink(0.4)}` } : null),
            }}
          >
            <summary
              style={{
                fontSize: 19,
                fontWeight: 800,
                letterSpacing: "-0.005em",
                lineHeight: 1.35,
                padding: "20px 0",
              }}
            >
              <span>{it.q}</span>
              <span className="faq-mark" aria-hidden="true" style={{ color: ACCENT }} />
            </summary>
            <p style={{ fontSize: 17, lineHeight: 1.6, margin: "0 0 22px", maxWidth: 760, color: ink(0.78) }}>
              {it.a}
            </p>
          </details>
        ))}
      </div>
    </Section>
  );
}
