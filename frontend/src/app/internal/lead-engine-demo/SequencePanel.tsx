"use client";

import { useMemo, useState } from "react";

import { ACCENT, BG, INK, SURFACE, ink } from "@/lib/tokens";

import type { Lead } from "./data";
import { buildQueue, heldBackCount, SEQUENCE_PLAN } from "./pipelineData";
import { CAPS, DIVIDER, FieldLabel, HAIRLINE, MONO, SliderField } from "./ui";

const WINDOWS = ["Tue\u2013Thu, 08:00\u201310:00 CET", "Mon\u2013Fri, 07:00\u201309:00 CET", "Recipient local morning"];

/** The cadence, the send window/throttle controls and a per-lead approval
 * queue \u2014 nothing sends until the visitor approves rows and clicks send. */
export function SequencePanel({ leads, onSend }: { leads: Lead[]; onSend: () => void }) {
  const queue = useMemo(() => buildQueue(leads), [leads]);
  const held = useMemo(() => heldBackCount(leads), [leads]);

  const [approved, setApproved] = useState<Set<string>>(() => new Set());
  const [window, setWindow] = useState(WINDOWS[0] as string);
  const [throttle, setThrottle] = useState(18);
  const [stopOnReply, setStopOnReply] = useState(true);
  const [sent, setSent] = useState(false);

  const toggle = (leadId: string) => {
    setApproved((prev) => {
      const next = new Set(prev);
      if (next.has(leadId)) next.delete(leadId);
      else next.add(leadId);
      return next;
    });
  };
  const approveAll = () => setApproved(new Set(queue.map((q) => q.leadId)));
  const send = () => {
    if (approved.size === 0) approveAll();
    setSent(true);
    onSend();
  };

  const approvedCount = approved.size;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div data-cols style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr", gap: 8, alignItems: "start" }}>
        <div style={{ border: `2px solid ${INK}`, background: BG }}>
          <div style={{ ...CAPS, padding: "12px 15px", borderBottom: `1px solid ${DIVIDER}` }}>The cadence · 7 touches over 25 days</div>
          {SEQUENCE_PLAN.map((s) => (
            <div key={s.day} style={{ display: "flex", alignItems: "baseline", gap: 9, flexWrap: "wrap", padding: "11px 15px", borderBottom: `1px solid ${HAIRLINE}` }}>
              <span style={{ flex: "none", width: 46, fontSize: 11, fontWeight: 800 }}>{s.day}</span>
              <span style={{ flex: "none", fontSize: 9.5, fontWeight: 800, letterSpacing: "0.06em", textTransform: "uppercase", border: `1px solid ${ink(0.3)}`, padding: "2px 8px" }}>
                {s.channel}
              </span>
              <span style={{ flex: "1 1 100%", minWidth: 0, fontSize: 12.5, lineHeight: 1.45, order: 3, paddingLeft: 55, color: ink(0.8) }}>{s.action}</span>
              <span style={{ marginLeft: "auto", flex: "none", fontSize: 11, fontWeight: 700, fontFamily: MONO, whiteSpace: "nowrap" }}>{s.rate}</span>
            </div>
          ))}
        </div>

        <div style={{ border: `2px solid ${INK}`, background: BG, padding: 16, display: "flex", flexDirection: "column", gap: 15 }}>
          <div>
            <FieldLabel>Sending window</FieldLabel>
            <select
              value={window}
              onChange={(e) => setWindow(e.target.value)}
              style={{ width: "100%", border: `1px solid ${ink(0.3)}`, background: BG, color: INK, padding: "9px 10px", fontSize: 12.5, fontWeight: 700, fontFamily: "var(--font-heading)" }}
            >
              {WINDOWS.map((w) => (
                <option key={w} value={w}>
                  {w}
                </option>
              ))}
            </select>
          </div>
          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginBottom: 8 }}>
              <FieldLabel>Daily cap</FieldLabel>
              <span style={{ marginLeft: "auto", fontSize: 12, fontWeight: 800, color: ACCENT }}>{throttle} / day</span>
            </div>
            <SliderField value={throttle} onChange={setThrottle} min={3} max={40} lo="3" hi="40" valueLabel={`${throttle}`} />
            <div style={{ fontSize: 11.5, color: ink(0.55), marginTop: 5 }}>Above 25/day from one mailbox your deliverability starts to slip.</div>
          </div>
          <button
            type="button"
            onClick={() => setStopOnReply((v) => !v)}
            style={{ display: "flex", alignItems: "center", gap: 9, textAlign: "left", background: "transparent", border: 0, padding: 0, cursor: "pointer", fontSize: 12.5, fontWeight: 800 }}
          >
            <span
              style={{
                flex: "none",
                width: 16,
                height: 16,
                border: `1px solid ${ink(0.3)}`,
                background: stopOnReply ? INK : "transparent",
                color: BG,
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 11,
              }}
            >
              {stopOnReply ? "\u2713" : ""}
            </span>
            Stop the whole sequence on any reply
          </button>
          <div style={{ borderTop: `1px solid ${HAIRLINE}`, paddingTop: 12, fontSize: 12.5, lineHeight: 1.55, color: ink(0.68) }}>
            <b style={{ color: INK }}>{held} company-only leads are held back.</b> No named contact above your confidence floor, so they never enter a sequence — they go to a call list instead.
          </div>
        </div>
      </div>

      <div style={{ border: `2px solid ${INK}`, background: BG }}>
        <div style={{ padding: "12px 15px", borderBottom: `1px solid ${DIVIDER}`, display: "flex", alignItems: "center", gap: 11, flexWrap: "wrap" }}>
          <span style={{ ...CAPS }}>Approval queue</span>
          <span style={{ fontSize: 11.5, fontWeight: 800, color: ink(0.6) }}>{approvedCount} of {queue.length} approved</span>
          <button
            type="button"
            onClick={approveAll}
            style={{ marginLeft: "auto", fontSize: 11.5, fontWeight: 800, background: BG, border: `1px solid ${ink(0.3)}`, padding: "7px 13px", cursor: "pointer" }}
          >
            Approve all
          </button>
        </div>
        <div style={{ overflow: "auto" }}>
          <div style={{ minWidth: 680 }}>
            {queue.map((q) => {
              const ok = approved.has(q.leadId);
              return (
                <div
                  key={q.leadId}
                  style={{ display: "flex", alignItems: "center", gap: 11, padding: "10px 15px", borderBottom: `1px solid ${HAIRLINE}`, background: ok ? BG : SURFACE }}
                >
                  <button
                    type="button"
                    onClick={() => toggle(q.leadId)}
                    aria-pressed={ok}
                    style={{ flex: "none", width: 17, height: 17, border: `1.5px solid ${ok ? INK : ink(0.3)}`, background: "transparent", cursor: "pointer", padding: 0, display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 800 }}
                  >
                    {ok ? "\u2713" : ""}
                  </button>
                  <span style={{ flex: 1.4, minWidth: 130 }}>
                    <span style={{ display: "block", fontSize: 13, fontWeight: 800 }}>{q.company}</span>
                    <span style={{ display: "block", fontSize: 10.5, color: ink(0.55) }}>{q.city}</span>
                  </span>
                  <span style={{ flex: 1.5, minWidth: 140 }}>
                    <span style={{ display: "block", fontSize: 12.5, fontWeight: 800 }}>{q.contact}</span>
                    <span style={{ display: "block", fontSize: 10.5, color: ink(0.55), overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{q.role}</span>
                  </span>
                  <span style={{ flex: 0.9, minWidth: 88, fontSize: 11.5, fontWeight: 800, color: ink(0.6) }}>{q.channel}</span>
                  <span style={{ flex: 0.7, minWidth: 70, fontSize: 11.5, fontWeight: 800, fontFamily: MONO }}>{q.slot}</span>
                  <span style={{ flex: 0.8, minWidth: 84, fontSize: 11, fontWeight: 800, textAlign: "right", color: sent ? ACCENT : ok ? INK : ink(0.6) }}>
                    {sent ? "Sent" : ok ? "Approved" : "Needs review"}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
        <div style={{ padding: "13px 15px", display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", borderTop: `1px solid ${HAIRLINE}` }}>
          {!sent ? (
            <button type="button" className="btn btn-accent" style={{ fontSize: 13, padding: "12px 20px" }} onClick={send}>
              {approvedCount ? `Send ${approvedCount} approved \u2192` : "Approve all and send \u2192"}
            </button>
          ) : (
            <span style={{ display: "inline-flex", alignItems: "center", gap: 9, border: `1px solid ${INK}`, padding: "11px 16px", fontSize: 13, fontWeight: 800 }}>
              {Math.max(approvedCount, queue.length)} sequences live · first send at 08:10
            </span>
          )}
          <span style={{ fontSize: 11.5, color: ink(0.55), minWidth: 0 }}>
            Every send is logged against the signal that found the lead, so results can tell you which evidence actually converts.
          </span>
        </div>
      </div>
    </div>
  );
}