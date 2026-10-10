"use client";

import { useDialogFocus } from "@/lib/useDialogFocus";
import { useEffect, useId, useState, type CSSProperties } from "react";
import { BG, CUT, GRAPHITE, INK, OK, PENCIL, PENCIL_WASH, ink } from "@/lib/tokens";

import { adaptPayload, buildWebhookEvent } from "../crmAdapters";
import type { Lead } from "../data";
import type { CrmAdapterType, WebhookConfig, WebhookDeliveryAttempt } from "../types/continuous";
import { CAPS, CARD, HAIRLINE, MONO } from "../ui";
import { webhookDispatcher, rememberWebhookConfig } from "../webhookDispatcher";

const BUTTON_BASE: CSSProperties = {
  appearance: "none",
  border: "none",
  borderRadius: 2,
  fontFamily: "var(--font-sans)",
  fontSize: 13,
  cursor: "pointer",
};

export interface WebhookSettingsModalProps {
  sampleLead: Lead;
  isOpen: boolean;
  onClose: () => void;
}

export function WebhookSettingsModal({
  sampleLead,
  isOpen,
  onClose,
}: WebhookSettingsModalProps) {
  const dialogRef = useDialogFocus<HTMLDivElement>(isOpen, onClose);
  const modalTitleId = useId();

  const [url, setUrl] = useState("");
  const [secretKey, setSecretKey] = useState("");
  const [adapterType, setAdapterType] = useState<CrmAdapterType>("attio");
  const [isDispatching, setIsDispatching] = useState(false);
  const [testResult, setTestResult] = useState<WebhookDeliveryAttempt | null>(null);
  const [activeTab, setActiveTab] = useState<"config" | "preview" | "history">("config");

  useEffect(() => {
    if (!url.trim() || !secretKey.trim()) return;
    rememberWebhookConfig({
      enabled: true,
      url,
      secretKey,
      adapterType,
      maxRetries: 3,
    });
  }, [url, secretKey, adapterType]);

  if (!isOpen) return null;

  const currentConfig: WebhookConfig = {
    enabled: true,
    url,
    secretKey,
    adapterType,
    maxRetries: 3,
  };

  const sampleEvent = buildWebhookEvent(sampleLead);
  const adaptedPayload = adaptPayload(sampleEvent, adapterType);

  const handleTestDispatch = async () => {
    setIsDispatching(true);
    setTestResult(null);

    try {
      const attempt = await webhookDispatcher.dispatchEvent(sampleEvent, currentConfig);
      setTestResult(attempt);
    } catch (err) {
      setTestResult({
        id: `err_${Date.now()}`,
        timestamp: new Date().toISOString().replace("T", " ").substring(0, 19),
        eventId: sampleEvent.eventId,
        idempotencyKey: sampleEvent.idempotencyKey,
        targetUrl: url,
        adapterType,
        statusCode: null,
        success: false,
        latencyMs: 140,
        error: String(err),
      });
    } finally {
      setIsDispatching(false);
    }
  };

  const history = webhookDispatcher.getHistory();

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={modalTitleId}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        background: "rgba(0, 0, 0, 0.45)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "clamp(12px, 3vw, 24px)",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        style={{
          ...CARD,
          width: "100%",
          maxWidth: 720,
          maxHeight: "90vh",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          background: BG,
          border: `1px solid ${ink(0.25)}`,
          boxShadow: "0 20px 40px rgba(0,0,0,0.18)",
        }}
      >
        {/* Modal Header */}
        <div
          style={{
            padding: "16px 20px",
            borderBottom: `1px solid ${HAIRLINE}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
          }}
        >
          <div style={{ minWidth: 0 }}>
            <h2
              id={modalTitleId}
              style={{
                fontSize: 16,
                fontWeight: 650,
                color: INK,
                margin: 0,
                letterSpacing: "-0.01em",
              }}
            >
              Continuous Webhook & CRM Sync Configuration
            </h2>
            <p style={{ margin: "2px 0 0", fontSize: 12.5, color: GRAPHITE }}>
              Cryptographic HMAC-SHA256 event dispatching with RFC 7240 Idempotency Keys.
            </p>
          </div>
          <button
            onClick={onClose}
            style={{
              ...BUTTON_BASE,
              padding: "4px 10px",
              fontSize: 13,
              background: PENCIL_WASH,
              cursor: "pointer",
            }}
          >
            ✕ Close
          </button>
        </div>

        {/* Tab Navigation */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            borderBottom: `1px solid ${HAIRLINE}`,
            background: PENCIL_WASH,
          }}
        >
          {(
            [
              { id: "config", label: "Connection & Secret" },
              { id: "preview", label: "Payload Preview (JSON)" },
              { id: "history", label: `Delivery Log (${history.length})` },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                padding: "10px 18px",
                fontSize: 12.5,
                fontWeight: 600,
                color: activeTab === t.id ? INK : GRAPHITE,
                background: activeTab === t.id ? BG : "transparent",
                border: "none",
                borderBottom: activeTab === t.id ? `2px solid ${INK}` : "2px solid transparent",
                cursor: "pointer",
                fontFamily: "inherit",
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Tab Content */}
        <div style={{ padding: "20px", overflowY: "auto", flex: 1, display: "flex", flexDirection: "column", gap: 16 }}>
          {activeTab === "config" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Target Adapter */}
              <div>
                <label style={{ ...CAPS, color: PENCIL, display: "block", marginBottom: 6 }}>
                  Target CRM / Destination System
                </label>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(130px, 100%), 1fr))", gap: 8 }}>
                  {(
                    [
                      { id: "attio", label: "Attio CRM v2" },
                      { id: "hubspot", label: "HubSpot CRM v3" },
                      { id: "salesforce", label: "Salesforce SObject" },
                      { id: "generic_webhook", label: "Custom / Make / Zapier" },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.id}
                      onClick={() => setAdapterType(item.id)}
                      style={{
                        padding: "10px 12px",
                        borderRadius: 2,
                        border: adapterType === item.id ? `1.5px solid ${INK}` : `1px solid ${HAIRLINE}`,
                        background: adapterType === item.id ? PENCIL_WASH : BG,
                        fontWeight: adapterType === item.id ? 650 : 500,
                        fontSize: 12.5,
                        color: INK,
                        cursor: "pointer",
                        textAlign: "center",
                      }}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Endpoint URL */}
              <div>
                <label style={{ ...CAPS, color: PENCIL, display: "block", marginBottom: 6 }}>
                  Webhook Endpoint URL (Egress Guard Protected)
                </label>
                <input
                  type="url"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  style={{
                    width: "100%",
                    padding: "8px 12px",
                    fontFamily: MONO,
                    fontSize: 12.5,
                    border: `1px solid ${HAIRLINE}`,
                    borderRadius: 2,
                    background: BG,
                    color: INK,
                    boxSizing: "border-box",
                  }}
                  placeholder="//your-crm-bridge.com/webhooks/phiuto"
                />
              </div>

              {/* Secret Key */}
              <div>
                <label style={{ ...CAPS, color: PENCIL, display: "block", marginBottom: 6 }}>
                  Shared Signing Secret (HMAC-SHA256)
                </label>
                <input
                  type="text"
                  value={secretKey}
                  onChange={(e) => setSecretKey(e.target.value)}
                  style={{
                    width: "100%",
                    padding: "8px 12px",
                    fontFamily: MONO,
                    fontSize: 12.5,
                    border: `1px solid ${HAIRLINE}`,
                    borderRadius: 2,
                    background: BG,
                    color: INK,
                    boxSizing: "border-box",
                  }}
                  placeholder="Signing secret"
                />
              </div>

              {/* Security Banner */}
              <div
                style={{
                  padding: "10px 12px",
                  background: PENCIL_WASH,
                  border: `1px solid ${ink(0.12)}`,
                  borderRadius: 2,
                  fontSize: 12,
                  color: GRAPHITE,
                  lineHeight: 1.4,
                }}
              >
                🔒 <strong>Cryptographic Guarantee:</strong> Every outbound payload contains an{" "}
                <code style={{ fontFamily: MONO, color: INK }}>X-Phiuto-Signature-256</code> header and an{" "}
                <code style={{ fontFamily: MONO, color: INK }}>Idempotency-Key</code> header to ensure
                downstream systems never duplicate accounts or process tampered requests.
              </div>

              {/* Dispatch Action */}
              <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 4 }}>
                <button
                  onClick={handleTestDispatch}
                  disabled={isDispatching}
                  style={{
                    ...BUTTON_BASE,
                    padding: "9px 18px",
                    background: INK,
                    color: "#fff",
                    fontWeight: 650,
                    cursor: isDispatching ? "wait" : "pointer",
                  }}
                >
                  {isDispatching ? "Simulating delivery..." : "Simulate a test delivery"}
                </button>
              </div>

              {/* Test Result Feedback */}
              {testResult && (
                <div
                  style={{
                    padding: "12px 14px",
                    borderRadius: 2,
                    border: testResult.success ? `1px solid ${OK}` : `1px solid ${CUT}`,
                    background: testResult.success ? ink(0.04) : ink(0.06),
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span
                      style={{
                        fontSize: 12.5,
                        fontWeight: 700,
                        color: testResult.success ? OK : CUT,
                      }}
                    >
                      {testResult.success ? "✓ Simulated delivery (HTTP 200 OK). Nothing was sent." : `✕ Delivery Failed (${testResult.error || "Unknown Error"})`}
                    </span>
                    <span style={{ fontSize: 11.5, fontFamily: MONO, color: GRAPHITE }}>
                      Latency: {testResult.latencyMs}ms
                    </span>
                  </div>
                  <span style={{ fontSize: 11, fontFamily: MONO, color: PENCIL }}>
                    Idempotency-Key: {testResult.idempotencyKey}
                  </span>
                </div>
              )}
            </div>
          )}

          {activeTab === "preview" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ ...CAPS, color: PENCIL }}>
                  Adapted Schema: {adapterType.toUpperCase()}
                </span>
                <span style={{ fontSize: 11, fontFamily: MONO, color: GRAPHITE }}>
                  Event ID: {sampleEvent.eventId}
                </span>
              </div>
              <pre
                style={{
                  margin: 0,
                  padding: 14,
                  background: INK,
                  color: "#e6e6e6",
                  fontSize: 11.5,
                  lineHeight: 1.5,
                  borderRadius: 2,
                  overflowX: "auto",
                  fontFamily: MONO,
                  maxHeight: 340,
                }}
              >
                {JSON.stringify(adaptedPayload, null, 2)}
              </pre>
            </div>
          )}

          {activeTab === "history" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {history.length === 0 ? (
                <div style={{ padding: "30px 20px", textAlign: "center", color: GRAPHITE, fontSize: 13 }}>
                  No webhook delivery attempts recorded yet. Click <strong>Simulate a test delivery</strong> to see one. Nothing leaves this page.
                </div>
              ) : (
                history.map((item) => (
                  <div
                    key={item.id}
                    style={{
                      padding: "10px 12px",
                      background: BG,
                      border: `1px solid ${HAIRLINE}`,
                      borderRadius: 2,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 8,
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span
                        style={{
                          fontSize: 10,
                          fontWeight: 700,
                          padding: "2px 6px",
                          borderRadius: 2,
                          background: item.success ? OK : CUT,
                          color: "#fff",
                          fontFamily: MONO,
                        }}
                      >
                        {item.success ? "HTTP 200" : (item.statusCode ? `HTTP ${item.statusCode}` : "ERROR")}
                      </span>
                      <span style={{ fontSize: 12.5, fontWeight: 600, color: INK }}>
                        {item.adapterType.toUpperCase()}
                      </span>
                      <span style={{ fontSize: 11.5, color: GRAPHITE, fontFamily: MONO }}>
                        {item.targetUrl}
                      </span>
                    </div>
                    <div style={{ fontSize: 11.5, fontFamily: MONO, color: GRAPHITE }}>
                      {item.latencyMs}ms • {item.timestamp.slice(11)}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
