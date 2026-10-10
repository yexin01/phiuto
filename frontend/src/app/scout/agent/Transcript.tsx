"use client";

import type { CSSProperties } from "react";

import { Answer } from "./answer/Answer";
import { LABELS } from "./labels.ts";
import type { Message } from "./machine.ts";

const LOG: CSSProperties = { display: "grid", gap: "var(--space-3)", margin: 0, padding: 0, minWidth: 0 };
const USER: CSSProperties = {
  justifySelf: "end",
  maxWidth: "88%",
  padding: "var(--space-2) var(--space-3)",
  border: "1px solid var(--color-divider)",
  borderRadius: "var(--radius-md)",
  background: "var(--color-surface)",
  overflowWrap: "anywhere",
};
const ASSISTANT: CSSProperties = { minWidth: 0, overflowWrap: "anywhere" };
const TEXT: CSSProperties = { margin: 0, fontFamily: "var(--font-sans)", fontSize: "var(--text-ui)", lineHeight: 1.5 };

/**
 * The conversation: a log that exists before it has content (a live region must be mounted first), and
 * each message or complete answer arrives in it as one node. There is no token streaming. User text and
 * any assistant text without an answer are React text nodes, never parsed.
 */
export function Transcript({ messages }: { messages: readonly Message[] }) {
  return (
    <div role="log" aria-label={LABELS.log} data-agent-log style={LOG}>
      {messages.map((m) => (
        <div key={m.id} data-agent-msg={m.role} style={m.role === "user" ? USER : ASSISTANT}>
          {m.role === "assistant" && m.answer ? <Answer answer={m.answer} /> : <p style={TEXT}>{m.text}</p>}
        </div>
      ))}
    </div>
  );
}
