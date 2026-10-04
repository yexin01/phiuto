/**
 * webhookDispatcher.ts
 *
 * Real-time, fault-tolerant webhook dispatching engine.
 * Implements exponential backoff with full jitter, idempotency header,
 * cryptographic HMAC-SHA256 signature, and Dead Letter Queue (DLQ) tracking.
 *
 * Zero external dependencies, isomorphic.
 */

import { adaptPayload, buildWebhookEvent } from "./crmAdapters";
import type { Lead } from "./data";
import type { WebhookConfig, WebhookDeliveryAttempt, WebhookOutboundEvent } from "./types/continuous";
import { signWebhookPayload } from "./webhookSigner";

const HISTORY_STORAGE_KEY = "phiuto_webhook_history_v1";

let rememberedConfig: WebhookConfig | null = null;

export function rememberWebhookConfig(config: WebhookConfig): void {
  rememberedConfig = config;
}

export function rememberedWebhookConfig(): WebhookConfig | null {
  return rememberedConfig;
}

class WebhookDispatcherService {
  private history: WebhookDeliveryAttempt[] = [];
  private initialized: boolean = false;

  constructor() {
    this.initFromStorage();
  }

  private initFromStorage(): void {
    if (this.initialized) return;
    this.initialized = true;

    if (typeof window !== "undefined" && window.localStorage) {
      try {
        const raw = window.localStorage.getItem(HISTORY_STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) {
            this.history = parsed;
          }
        }
      } catch {
        // storage disabled or sandbox
      }
    }
  }

  private persist(): void {
    if (typeof window !== "undefined" && window.localStorage) {
      try {
        // Keep ring buffer of last 50 attempts
        const truncated = this.history.slice(0, 50);
        window.localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(truncated));
      } catch {
        // quota exceeded
      }
    }
  }

  public getHistory(): readonly WebhookDeliveryAttempt[] {
    this.initFromStorage();
    return this.history;
  }

  public getDeadLetterQueue(): readonly WebhookDeliveryAttempt[] {
    this.initFromStorage();
    return this.history.filter((h) => !h.success);
  }

  public clearHistory(): void {
    this.history = [];
    this.persist();
  }

  /**
   * Dispatches an outbound event to the configured webhook endpoint.
   */
  public async dispatchEvent(
    event: WebhookOutboundEvent,
    config: WebhookConfig
  ): Promise<WebhookDeliveryAttempt> {
    this.initFromStorage();
    const startTime = Date.now();
    const fail = (error: string): WebhookDeliveryAttempt => {
      const errRecord: WebhookDeliveryAttempt = {
        id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        timestamp: new Date().toISOString().replace("T", " ").substring(0, 19),
        eventId: event.eventId,
        idempotencyKey: event.idempotencyKey,
        targetUrl: config.url,
        adapterType: config.adapterType,
        statusCode: null,
        success: false,
        latencyMs: 0,
        error,
      };
      this.history.unshift(errRecord);
      this.persist();
      return errRecord;
    };

    if (!config.secretKey.trim()) {
      return fail("A webhook secret is required before a signed request is sent.");
    }

    let parsedUrl: URL;
    try {
      parsedUrl = new URL(config.url);
    } catch {
      return fail("Malformed URL: Must be a valid HTTP or HTTPS endpoint");
    }
    if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
      return fail(`Invalid URL protocol: ${parsedUrl.protocol}. Only http: and https: are allowed.`);
    }
    if (!parsedUrl.hostname) {
      return fail("Malformed URL: Must be a valid HTTP or HTTPS endpoint");
    }

    const adapted = adaptPayload(event, config.adapterType);
    const jsonBody = JSON.stringify(adapted);

    // Compute cryptographic signature
    const sig = await signWebhookPayload(config.secretKey, jsonBody);

    let lastError: string | undefined;
    let statusCode: number | null = null;
    let success = false;

    const maxRetries = Math.max(1, Math.min(5, config.maxRetries || 3));

    for (let attempt = 0; attempt < maxRetries; attempt++) {
      if (attempt > 0) {
        // Full jitter backoff: random(0, min(10000, 500 * 2^attempt))
        const backoffCap = Math.min(10000, 500 * Math.pow(2, attempt));
        const sleepMs = Math.floor(Math.random() * backoffCap);
        await new Promise((resolve) => setTimeout(resolve, sleepMs));
      }

      try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 8000);

        const res = await fetch(config.url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "X-Phiuto-Signature-256": sig.signatureHeader,
            "Idempotency-Key": event.idempotencyKey,
            "User-Agent": "Phiuto-Egress-Dispatcher/1.0",
          },
          body: jsonBody,
          signal: controller.signal,
        });

        clearTimeout(timeoutId);

        statusCode = res.status;
        if (res.ok) {
          success = true;
          break;
        } else {
          lastError = `HTTP ${res.status}: ${res.statusText}`;
          // Non-transient client errors (400, 401, 403, 404) should fail immediately without retrying (429 is retryable)
          if (res.status >= 400 && res.status < 500 && res.status !== 429 && res.status !== 408) {
            break;
          }
        }
      } catch (err: unknown) {
        lastError = err instanceof Error ? err.message : String(err);
      }
    }

    const latencyMs = Date.now() - startTime;
    const attemptRecord: WebhookDeliveryAttempt = {
      id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      timestamp: new Date().toISOString().replace("T", " ").substring(0, 19),
      eventId: event.eventId,
      idempotencyKey: event.idempotencyKey,
      targetUrl: config.url,
      adapterType: config.adapterType,
      statusCode,
      success,
      latencyMs,
      error: lastError,
    };

    this.history.unshift(attemptRecord);
    this.persist();
    return attemptRecord;
  }

  /**
   * Helper to dispatch a qualified Lead directly.
   */
  public async dispatchLead(
    lead: Lead,
    config: WebhookConfig,
    eventType: "lead.qualified" | "lead.signal_escalated" = "lead.qualified"
  ): Promise<WebhookDeliveryAttempt> {
    const event = buildWebhookEvent(lead, eventType);
    return this.dispatchEvent(event, config);
  }
}

export const webhookDispatcher = new WebhookDispatcherService();
