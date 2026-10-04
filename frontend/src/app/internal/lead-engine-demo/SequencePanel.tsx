"use client";

import { useId, useMemo, useState } from "react";

import { Tick } from "@/components/Proof";

import type { Lead } from "./data";
import { buildQueue, heldBackCount, SEQUENCE_PLAN } from "./pipelineData";
import { Illustrative, SliderField } from "./ui";

const WINDOWS = ["Tue–Thu, 08:00–10:00 CET", "Mon–Fri, 07:00–09:00 CET", "Recipient local morning"];

const SERIF = "var(--font-serif)";
const HAIR = "1px solid var(--color-hairline)";
const RULE = "1px solid var(--color-divider)";

/** Past this, one mailbox starts to hurt its own deliverability. */
const SAFE_CAP = 25;

/**
 * The cadence, the sending controls and a per-lead approval queue. Nothing
 * sends until the visitor approves rows and presses send: approval is the one
 * marked point where anything leaves the building.
 */
export function SequencePanel({ leads, onSend }: { leads: Lead[]; onSend: () => void }) {
  const queue = useMemo(() => buildQueue(leads), [leads]);
  const held = useMemo(() => heldBackCount(leads), [leads]);
  const uid = useId();

  const [approved, setApproved] = useState<Set<string>>(() => new Set());
  const [sendWindow, setSendWindow] = useState(WINDOWS[0] as string);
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
  const firstSlot = (queue.find((q) => approved.has(q.leadId)) ?? queue[0])?.slot ?? "";
  const [firstDay = "", firstTime = ""] = firstSlot.split(" ");
  const lastDay = SEQUENCE_PLAN[SEQUENCE_PLAN.length - 1]?.day.replace("Day ", "") ?? "";
  const overCap = throttle > SAFE_CAP;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "clamp(40px, 5vw, 64px)" }}>
      <div
        data-cols
        style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)", gap: "clamp(28px, 4vw, 56px)", alignItems: "start" }}
      >
        {/* The cadence. */}
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: "2px 14px", paddingBottom: 12, borderBottom: RULE }}>
            <h3 style={{ fontFamily: "var(--font-sans)", fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: 0 }}>The cadence</h3>
            <span style={{ fontSize: 13.5, color: "var(--color-graphite)", fontVariantNumeric: "tabular-nums" }}>
              {SEQUENCE_PLAN.length} touches over {lastDay} days
            </span>
            <span style={{ marginLeft: "auto" }}>
              <Illustrative>Illustrative rates</Illustrative>
            </span>
          </div>
          <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
            {SEQUENCE_PLAN.map((s) => (
              <li
                key={s.day}
                style={{
                  display: "grid",
                  gridTemplateColumns: "4.2rem minmax(0, 1fr) auto",
                  gap: "2px 16px",
                  alignItems: "baseline",
                  padding: "13px 0",
                  borderBottom: HAIR,
                }}
              >
                <span style={{ fontSize: 13.5, fontWeight: 650, fontVariantNumeric: "tabular-nums" }}>{s.day}</span>
                <span style={{ minWidth: 0 }}>
                  <span style={{ display: "block", fontSize: 13, fontWeight: 550, color: "var(--color-ink-2)" }}>{s.channel}</span>
                  <span style={{ display: "block", fontFamily: SERIF, fontSize: 16, lineHeight: 1.45 }}>{s.action}</span>
                </span>
                <span style={{ fontSize: 13, color: "var(--color-graphite)", whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                  {s.rate}
                </span>
              </li>
            ))}
          </ol>
        </div>

        {/* The controls. */}
        <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 26 }}>
          <div>
            <label className="label" htmlFor={`${uid}-window`}>
              Sending window
            </label>
            <select id={`${uid}-window`} className="input" value={sendWindow} onChange={(e) => setSendWindow(e.target.value)}>
              {WINDOWS.map((w) => (
                <option key={w} value={w}>
                  {w}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="label" htmlFor={`${uid}-cap`} style={{ marginBottom: 0 }}>
              Daily cap
            </label>
            <SliderField
              id={`${uid}-cap`}
              value={throttle}
              onChange={setThrottle}
              min={3}
              max={40}
              lo="3"
              hi="40"
              valueLabel={`${throttle} a day`}
            />
            <p
              style={{
                display: "flex",
                alignItems: "baseline",
                gap: 7,
                margin: "8px 0 0",
                fontSize: 13.5,
                lineHeight: 1.45,
                color: overCap ? "var(--color-cut)" : "var(--color-graphite)",
                transition: "color 180ms var(--ease-out)",
              }}
            >
              {overCap ? (
                <span style={{ alignSelf: "center", display: "inline-flex" }}>
                  <Tick kind="cut" size={12} />
                </span>
              ) : null}
              <span>Above {SAFE_CAP} a day from one mailbox, your deliverability starts to slip.</span>
            </p>
          </div>

          <label style={{ display: "flex", alignItems: "flex-start", gap: 10, fontSize: 14.5, lineHeight: 1.45, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={stopOnReply}
              onChange={(e) => setStopOnReply(e.target.checked)}
              style={{ width: 18, height: 18, margin: "1px 0 0", flex: "none" }}
            />
            Stop the whole sequence on any reply
          </label>

          <p
            style={{
              display: "grid",
              gridTemplateColumns: "20px minmax(0, 1fr)",
              gap: 6,
              margin: 0,
              paddingTop: 18,
              borderTop: HAIR,
              fontSize: 14,
              lineHeight: 1.55,
              color: "var(--color-ink-2)",
            }}
          >
            <span style={{ paddingTop: 3 }}>
              <Tick kind="cut" size={13} />
            </span>
            <span>
              <b style={{ fontWeight: 650, color: "var(--color-text)" }}>
                {held} company-only {held === 1 ? "lead is" : "leads are"} held back.
              </b>{" "}
              No named contact above your confidence floor, so they never enter a sequence — they go to a call list instead.
            </span>
          </p>
        </div>
      </div>

      {/* The approval queue. */}
      <div style={{ minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "10px 16px", paddingBottom: 12 }}>
          <h3 id={`${uid}-queue`} style={{ fontFamily: "var(--font-sans)", fontSize: 15, fontWeight: 650, letterSpacing: 0, margin: 0 }}>
            Approval queue
          </h3>
          <span style={{ fontSize: 13.5, color: "var(--color-ink-2)", fontVariantNumeric: "tabular-nums" }}>
            {approvedCount} of {queue.length} approved
          </span>
          {!sent && (
            <button type="button" className="btn btn-outline" style={{ marginLeft: "auto" }} onClick={approveAll}>
              Approve all
            </button>
          )}
        </div>

        <div data-scroll-x tabIndex={0} role="region" aria-labelledby={`${uid}-queue`} style={{ borderTop: RULE }}>
          <table className="proof-table" style={{ minWidth: 720 }}>
            <thead>
              <tr>
                <th style={{ width: 48 }}>
                  <span style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clipPath: "inset(50%)", whiteSpace: "nowrap" }}>
                    Approve
                  </span>
                </th>
                <th>Company</th>
                <th>Contact</th>
                <th>Channel</th>
                <th>Send slot</th>
                <th style={{ textAlign: "right" }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {queue.map((q) => {
                const ok = approved.has(q.leadId);
                const status = sent ? (ok ? "Sent" : "Not sent") : ok ? "Approved" : "Needs review";
                return (
                  <tr key={q.leadId} className="table-row">
                    <td style={{ verticalAlign: "middle" }}>
                      <input
                        type="checkbox"
                        checked={ok}
                        disabled={sent}
                        onChange={() => toggle(q.leadId)}
                        aria-label={`Approve ${q.company}`}
                        style={{ width: 18, height: 18, margin: 0, display: "block", cursor: sent ? "default" : "pointer" }}
                      />
                    </td>
                    <td>
                      <span style={{ display: "block", fontWeight: 650 }}>{q.company}</span>
                      <span style={{ display: "block", fontSize: 13, color: "var(--color-graphite)" }}>{q.city}</span>
                    </td>
                    <td style={{ maxWidth: 240 }}>
                      <span style={{ display: "block", fontWeight: 550 }}>{q.contact}</span>
                      <span
                        style={{
                          display: "block",
                          fontSize: 13,
                          color: "var(--color-graphite)",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {q.role}
                      </span>
                    </td>
                    <td style={{ color: "var(--color-ink-2)", whiteSpace: "nowrap" }}>{q.channel}</td>
                    <td style={{ whiteSpace: "nowrap" }}>{q.slot}</td>
                    <td
                      style={{
                        textAlign: "right",
                        whiteSpace: "nowrap",
                        fontWeight: ok ? 650 : 400,
                        color: ok ? "var(--color-text)" : "var(--color-graphite)",
                      }}
                    >
                      {status}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "14px 24px", paddingTop: 20 }}>
          {!sent ? (
            <button type="button" className="btn btn-ink" onClick={send}>
              {approvedCount ? `Send ${approvedCount} approved` : "Approve all and send"}
            </button>
          ) : null}
          <p role="status" style={{ margin: 0, fontSize: 15, fontWeight: 650 }}>
            {sent
              ? `${approvedCount} ${approvedCount === 1 ? "sequence" : "sequences"} live. First send ${firstDay} at ${firstTime}.`
              : null}
          </p>
          <p className="hint" style={{ margin: 0, flex: "1 1 320px", minWidth: 0, maxWidth: "62ch" }}>
            Every send is logged against the signal that found the lead, so results can tell you which evidence actually converts.
          </p>
        </div>
      </div>
    </div>
  );
}
