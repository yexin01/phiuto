import type { CSSProperties } from "react";
import type { Metadata } from "next";
import { pageMetadata } from "@/lib/site";
import { Kicker, Section } from "@/components/Section";
import { PhiutoMark } from "@/components/PhiutoMark";

const ACCENT = "#ec3013";
const INK = "#201e1d";
const GROUND = "#f3f2f2";
/** The badge ground — the one near-black in the palette that is not the ink. */
const BADGE_GROUND = "#26232f";

export const metadata: Metadata = pageMetadata({
  title: "Identity",
  description:
    "The mosaic nose: the Phiuto mark built pixel by pixel from data itself. The dark circular badge, the red square tile, the lockups and the rules that govern them.",
  path: "/identity",
});

/** The two locked presentations, side by side at 180px. */
const HERO_PANEL: CSSProperties = {
  border: `2px solid ${INK}`,
  padding: "clamp(36px,5vw,64px) 32px",
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  gap: 28,
  minHeight: 340,
};

const HERO_LABEL: CSSProperties = {
  fontSize: 13,
  fontWeight: 700,
  letterSpacing: "0.08em",
  textTransform: "uppercase",
  color: "rgba(32,30,29,0.5)",
};

/** The three reduction specimens below the primary lockup. */
const SPECIMEN_PANEL: CSSProperties = {
  padding: "36px 24px",
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  gap: 22,
  minHeight: 210,
};

const SPECIMEN_LABEL: CSSProperties = { fontSize: 12, color: "rgba(32,30,29,0.5)" };

/** The archived board filenames. They are not links here (neither board has a route),
    but the boards' own link CSS paints them ink + underlined against the 50%-opacity
    sentence, and that emphasis is part of the design. */
const ARCHIVE_REF: CSSProperties = {
  color: INK,
  textDecoration: "underline",
  textUnderlineOffset: 3,
};

/** Mark + wordmark at text size — the header lockup, shown on both grounds. */
const LOCKUP_ROW: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: 12,
  fontSize: 24,
  fontWeight: 800,
  letterSpacing: "0.02em",
};

export default function IdentityPage() {
  return (
    <Section label="Logo board" rule={false} padding="64px clamp(20px,4.5vw,32px) 96px">
      <Kicker reveal={false} marginBottom={20}>
        Identity — the mark (locked)
      </Kicker>
      <h1
        style={{
          fontSize: "clamp(34px,4.5vw,54px)",
          fontWeight: 800,
          letterSpacing: "-0.02em",
          lineHeight: 1.06,
          margin: "0 0 16px",
          maxWidth: 900,
        }}
      >
        The mosaic nose.
      </h1>
      <p
        style={{
          fontSize: 18,
          lineHeight: 1.55,
          color: "rgba(32,30,29,0.72)",
          margin: "0 0 12px",
          maxWidth: 800,
        }}
      >
        <i>Fiuto</i> — the hunting dog&#39;s instinct for finding what can&#39;t be seen. The nose
        is built pixel by pixel from data itself, its wings dissolving into fragments still being
        gathered. Two locked presentations: the dark circular badge and the red square tile.
      </p>
      <p style={{ fontSize: 14, color: "rgba(32,30,29,0.5)", margin: "0 0 48px" }}>
        Previous mark (the gather) archived in{" "}
        <span style={ARCHIVE_REF}>phiuto-logo-gather.dc.html</span> · exploration in{" "}
        <span style={ARCHIVE_REF}>phiuto-logo-brainstorm.dc.html</span>
      </p>

      {/* ── The two locked presentations ───────────────────────────────── */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit,minmax(min(300px,100%),1fr))",
          gap: 8,
          margin: "0 0 8px",
        }}
      >
        <div style={HERO_PANEL}>
          <PhiutoMark size={180} frame="full" shape="circle" tile={BADGE_GROUND} ink={GROUND} />
          <span style={HERO_LABEL}>The badge — dark circle, ground-white nose</span>
        </div>
        <div style={HERO_PANEL}>
          <PhiutoMark size={180} frame="full" tile={ACCENT} ink={GROUND} />
          <span style={HERO_LABEL}>The tile — red square, app-icon ready</span>
        </div>
      </div>

      {/* ── Primary lockup ─────────────────────────────────────────────── */}
      <div
        style={{
          border: `2px solid ${INK}`,
          padding: "clamp(32px,5vw,56px) clamp(24px,5vw,64px)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: "clamp(20px,3vw,36px)",
          margin: "0 0 8px",
          flexWrap: "wrap",
        }}
      >
        <PhiutoMark
          size={96}
          frame="full"
          tile="none"
          ink={INK}
          midOpacity={0.55}
          farOpacity={0.28}
        />
        <span
          style={{
            fontSize: "clamp(48px,7.5vw,92px)",
            fontWeight: 800,
            letterSpacing: "-0.03em",
            lineHeight: 1,
          }}
        >
          PHIUTO
        </span>
      </div>
      <p style={{ fontSize: 13, color: "rgba(32,30,29,0.5)", margin: "0 0 48px" }}>
        Primary lockup — naked mark in ink + wordmark, Archivo 800. Clear space: one nostril width
        on all sides.
      </p>

      {/* ── Reductions and grounds ─────────────────────────────────────── */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit,minmax(min(220px,100%),1fr))",
          gap: 8,
          margin: "0 0 36px",
        }}
      >
        <div style={{ ...SPECIMEN_PANEL, border: "1px solid rgba(32,30,29,0.4)" }}>
          {/* Baseline-aligned so the three tiles sit on one line, as drawn. */}
          <span style={{ display: "inline-flex", alignItems: "flex-end", gap: 20 }}>
            <PhiutoMark size={32} frame="full" tileBleed tile={ACCENT} ink={GROUND} />
            <PhiutoMark size={20} frame="full" tileBleed tile={ACCENT} ink={GROUND} />
            <PhiutoMark size={14} frame="full" tileBleed tile={ACCENT} ink={GROUND} />
          </span>
          <span style={SPECIMEN_LABEL}>Small sizes — 32 · 20 · 14: the same mark, only scaled</span>
        </div>

        <div style={{ ...SPECIMEN_PANEL, border: "1px solid rgba(32,30,29,0.4)" }}>
          <span style={LOCKUP_ROW}>
            <PhiutoMark size={26} frame="full" tileBleed tile={ACCENT} ink={GROUND} />
            <span>PHIUTO</span>
          </span>
          <span style={SPECIMEN_LABEL}>Header lockup — the red tile at text size</span>
        </div>

        {/* On ink the tile disappears and the faintest scatter ring is dropped —
            at 26px on a dark ground it would only read as noise. */}
        <div style={{ ...SPECIMEN_PANEL, background: BADGE_GROUND }}>
          <span style={{ ...LOCKUP_ROW, color: GROUND }}>
            <PhiutoMark size={26} frame="full" tile="none" ink={GROUND} far={false} />
            <span>PHIUTO</span>
          </span>
          <span style={{ fontSize: 12, color: "rgba(243,242,242,0.55)" }}>
            On ink — the same mark in ground white
          </span>
        </div>
      </div>

      {/* ── Rules ──────────────────────────────────────────────────────── */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 800 }}>
        <div style={{ height: 2, background: "rgba(32,30,29,0.4)" }} />
        <p
          style={{
            fontSize: 15,
            lineHeight: 1.6,
            color: "rgba(32,30,29,0.72)",
            margin: "10px 0 0",
          }}
        >
          <b style={{ fontWeight: 800, color: INK }}>Rules.</b> The badge (dark circle) and the tile
          (red square) are the only two container forms — never a rounded square, never an outline
          circle. On light grounds use the naked ink mark. The mark is never simplified, redrawn or
          reduced — at any size it is the same full grid, only scaled. Never tint, never rotate.
        </p>
      </div>
    </Section>
  );
}
