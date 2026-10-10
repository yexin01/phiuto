/**
 * The agent's closed vocabularies and wire shapes, in one place. Types only: erased at run time,
 * so `node --test` loads this file as an empty module. Every importer writes `import type`.
 * Wire shapes follow the backend part, section 3 (final contract). Nothing here is a status or a
 * source tier the client invented: the client only reads them (frontend part, section 11). The
 * answer renderer's own node types (`BodyBlock`, `BodyInline`) live in `answer/inline.ts`.
 */

/** T0 read or point; T1 local, reversible view state; T2 spends Phiuto's money (no id in v1); T3 irreversible or leaves the browser. */
export type Tier = "T0" | "T1" | "T2" | "T3";

/** The 20 v1 action ids (`backend/phiuto/data/agent_actions.json` is canonical; `actions.ts` mirrors it in FE2). */
export type ActionId =
  | "scout.brief.fill" | "scout.brief.review" | "scout.brief.adjust" | "run.inspect.set"
  | "leads.pause.set" | "leads.view.set" | "leads.open" | "lead.queue.step" | "leads.filter.set"
  | "leads.filter.reset" | "dossier.tab.set" | "sources.lane.set" | "sources.filter.set"
  | "export.csv.download" | "export.brief.copy"
  | "scout.start" | "scout.link.copy" | "scout.again" | "scout.export.server" | "scout.delete";

/** The first 30 anchors (frontend part, section 4), `data-agent-anchor` values. */
export type AnchorId =
  | "scout.entry.website" | "scout.entry.context" | "scout.entry.offer" | "scout.entry.roles"
  | "scout.entry.signals" | "scout.entry.submit" | "scout.entry.readback" | "scout.entry.adjust"
  | "scout.run.status" | "scout.run.copylink" | "scout.run.inspect" | "scout.run.again"
  | "scout.export.delete" | "scout.leads.pause" | "scout.leads.search" | "scout.leads.fit80"
  | "scout.leads.timing" | "scout.leads.phone" | "scout.leads.disposition" | "scout.leads.reset"
  | "scout.leads.view" | "scout.lead.open" | "scout.leads.pick" | "scout.dossier.tab"
  | "scout.dossier.prev" | "scout.dossier.next" | "scout.leads.csv" | "scout.leads.briefcopy"
  | "scout.export.download" | "scout.sources.lane";

/** What the resolver says about an anchor (FE1 draws the ring from it). It never throws. */
export type Resolution =
  | { state: "found" | "obscured"; element: Element }
  | { state: "hidden"; element: Element; reveal?: AnchorId }
  | { state: "missing" | "blocked" | "ambiguous" };

/** The screen digest: closed enums, booleans, counts and lead ids only (section 3; `registry.digest()` builds it in FE2). */
export type Digest = {
  route?: "entry" | "run" | "other"; // a scalar: the backend's SCREEN_KEYS["route"] lists the allowed VALUES, not keys
  entry?: { step?: string; website_filled?: boolean; readback?: boolean; blocked?: string };
  run?: { phase?: string; stage?: string; leads_total?: number; retrying?: boolean };
  board?: {
    view?: string; shown?: number; total?: number; fit80?: boolean; timing?: boolean; phone?: boolean;
    disposition?: string; has_search?: boolean; paused?: boolean; selected_lead?: string;
  };
  sources?: { lane?: string; outcome?: string; has_filter_text?: boolean };
  ui?: { drawer_open?: boolean; nav_open?: boolean };
};

// ── the wire (backend part, section 3) ───────────────────────────────────────

export type Mode = "front" | "scout" | "deep";
/** The 202 of `POST /api/public/chat`. `left_today` and `chat_open` are null when the engine left them out. */
export type Accepted = { turn: string; mode: Mode; left_today: number | null; chat_open: boolean | null };

export type SourceTier = "A" | "B" | "C" | "unreviewed" | "own";
export type SourceAccess = "read" | "reviewed" | "link_only" | "snippet" | "own";
export type ClaimStatus = "stated" | "inferred" | "unknown";
export type NoticeCode = "instructions_ignored" | "source_unavailable" | "module_stale" | "ai_draft";

export type WireSource = {
  id: string; host: string; url: string; title: string; publisher: string;
  tier: SourceTier; cls: string; access: SourceAccess;
  fetched_at: string; published: string; stale: boolean; cited: boolean;
};
export type WireClaim = { text: string; status: ClaimStatus; source_ids: string[]; quote?: string };
export type WireBlock = { text: string; claims: WireClaim[] };

export type StatusFrame = { kind: "status"; seq: number; phase: "checking" | "working" | "writing" };
export type StepFrame = { kind: "step"; seq: number; tool: string; label: string; ok: boolean };
/** What `Answer.tsx` receives: the answer frame's payload after `cleanWire` and `normalizeText`. */
export type AnswerAst = {
  blocks: WireBlock[]; suggestions: string[]; sources: WireSource[]; notices: NoticeCode[]; lang: "sv" | "en"; partial?: boolean;
};
export type AnswerFrame = { kind: "answer"; seq: number } & AnswerAst;
export type IntentStep = { action_id: string; args: Record<string, unknown>; tier: Tier; confirm: boolean | null };
export type IntentFrame = { kind: "intent"; seq: number; mode: "guide" | "act"; steps: IntentStep[] };
export type RefusalFrame = { kind: "refusal"; seq: number; code: string; detail: string };
export type LimitFrame = { kind: "limit"; seq: number; left_today: number | null; retry_after_s: number | null };
export type Frame = StatusFrame | StepFrame | AnswerFrame | IntentFrame | RefusalFrame | LimitFrame;

export type EndStatus = "done" | "stopped" | "refused" | "limit" | "failed";
