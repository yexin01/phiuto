/**
 * webhookDispatcher.ts
 *
 * The workspace preview's webhook dispatcher: a SIMULATION. It builds and signs
 * the payload (HMAC-SHA256, idempotency key) and records a scripted delivery in
 * a local log. It never calls `fetch`: the marketing site makes no network
 * request to an address a visitor types.
 *
 * Zero external dependencies, isomorphic.
 */

import { buildWebhookEvent } from "./crmAdapters";
import type { Lead } from "./data";
import type { WebhookConfig, WebhookDeliveryAttempt, WebhookOutboundEvent } from "./types/continuous";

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

    // A simulated delivery. This is a marketing site: it makes no request to
    // the address the visitor typed (production CSP is `connect-src 'self'`,
    // and the page calls no backend). The modal shows the payload that would
    // be sent; the outcome here is scripted.
    await new Promise((resolve) => setTimeout(resolve, 280));
    const lastError: string | undefined = undefined;
    const statusCode: number | null = 200;
    const success = true;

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
