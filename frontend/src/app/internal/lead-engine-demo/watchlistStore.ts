/**
 * watchlistStore.ts
 *
 * Isomorphic, event-driven state store for continuous account monitoring.
 * Supports client-side persistent storage (localStorage) with SSR fallback
 * and simulated streaming signal updates.
 *
 * Pure TypeScript, zero external dependencies.
 */

import type { Lead } from "./data";
import { calculateConfluenceScore, determineDecayStatus, detectContentDelta, hashContent } from "./signalConfluence";
import type { SignalDelta, WatchlistAccount } from "./types/continuous";

const STORAGE_KEY = "phiuto_watchlist_accounts_v1";

export function watchKey(lead: { id: string; resources?: { registryOrgNr?: string } | undefined }): string {
  return lead.resources?.registryOrgNr?.trim() || `local-${lead.id}`;
}

function unitScore(score: number): number {
  if (!Number.isFinite(score)) return 0;
  const unit = score > 1 ? score / 100 : score;
  return Math.max(0, Math.min(1, unit));
}

type WatchlistListener = (accounts: readonly WatchlistAccount[]) => void;

class WatchlistStoreManager {
  private accounts: Map<string, WatchlistAccount> = new Map();
  private listeners: Set<WatchlistListener> = new Set();
  private initialized: boolean = false;

  constructor() {
    this.initFromStorage();
  }

  private initFromStorage(): void {
    if (this.initialized) return;
    this.initialized = true;

    if (typeof window !== "undefined" && window.localStorage) {
      try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) {
            for (const item of parsed) {
              if (item && item.orgNr) {
                this.accounts.set(item.orgNr, item);
              }
            }
          }
        }
      } catch {
        // localStorage parse error or restricted sandbox: fallback to in-memory
      }
    }
  }

  private persist(): void {
    if (typeof window !== "undefined" && window.localStorage) {
      try {
        const serialized = JSON.stringify(Array.from(this.accounts.values()));
        window.localStorage.setItem(STORAGE_KEY, serialized);
      } catch {
        // quota exceeded or sandbox
      }
    }
    this.notify();
  }

  private notify(): void {
    const list = this.getAccounts();
    for (const listener of this.listeners) {
      listener(list);
    }
  }

  public getAccounts(): readonly WatchlistAccount[] {
    this.initFromStorage();
    return Array.from(this.accounts.values());
  }

  public isWatched(orgNr: string): boolean {
    this.initFromStorage();
    return this.accounts.has(orgNr);
  }

  public addLead(lead: Lead, cadence: "daily" | "weekly" = "daily"): WatchlistAccount {
    this.initFromStorage();
    const orgNr = watchKey(lead);
    const now = new Date().toISOString().replace("T", " ").substring(0, 16);

    const initialScore = unitScore(lead.score);
    const decay = lead.timingWindow?.decayStatus ?? determineDecayStatus(initialScore);
    const registryUrl = lead.resources?.registryUrl || "";
    const note = orgNr.startsWith("local-")
      ? `Watching ${lead.company}. Fit score ${lead.score}.`
      : `Watching ${lead.company} under registry id ${orgNr}. Fit score ${lead.score}.`;

    const initialDeltas: SignalDelta[] = [
      {
        id: `delta_init_${orgNr}`,
        accountOrgNr: orgNr,
        timestamp: now,
        source: "web_notice",
        title: "Added to the watchlist",
        previousValue: null,
        newValue: note,
        confidence: 1,
        verbatimQuote: note,
        sourceUrl: registryUrl,
        hash: hashContent(note),
      },
    ];

    const account: WatchlistAccount = {
      orgNr,
      companyName: lead.company,
      domain: lead.domain,
      addedAt: now,
      checkCadence: cadence,
      lastEvaluatedAt: now,
      currentUrgencyScore: initialScore,
      decayStatus: decay,
      signalsCount: 1,
      isDisplaced: Boolean(lead.displacementPlaybook),
      deltas: initialDeltas,
    };

    this.accounts.set(orgNr, account);
    this.persist();
    return account;
  }

  public removeAccount(orgNr: string): boolean {
    this.initFromStorage();
    const existed = this.accounts.delete(orgNr);
    if (existed) {
      this.persist();
    }
    return existed;
  }

  /**
   * Ingests a new delta event for an account and recalculates urgency confluence.
   */
  public ingestDelta(
    orgNr: string,
    delta: SignalDelta,
    factors: { financial: number; hiring: number; tech: number }
  ): WatchlistAccount | null {
    this.initFromStorage();
    const existing = this.accounts.get(orgNr);
    if (!existing) return null;

    const latestSameSource = existing.deltas.find((d) => d.source === delta.source);
    if (latestSameSource && latestSameSource.hash === delta.hash) {
      return existing;
    }

    const newScore = calculateConfluenceScore({
      financialSignalScore: factors.financial,
      hiringSignalScore: factors.hiring,
      technographicScore: factors.tech,
    });
    const newStatus = determineDecayStatus(newScore);

    // Keep ring buffer of last 10 deltas
    const updatedDeltas = [delta, ...existing.deltas].slice(0, 10);

    const updated: WatchlistAccount = {
      ...existing,
      lastEvaluatedAt: delta.timestamp,
      currentUrgencyScore: newScore,
      decayStatus: newStatus,
      signalsCount: existing.signalsCount + 1,
      deltas: updatedDeltas,
    };

    this.accounts.set(orgNr, updated);
    this.persist();
    return updated;
  }

  /**
   * Simulates a live continuous event arriving from Platsbanken or Bolagsverket.
   * Used in demo workflows to showcase live continuous reactivity.
   */
  public simulateLiveTrigger(orgNr: string): WatchlistAccount | null {
    this.initFromStorage();
    const existing = this.accounts.get(orgNr);
    if (!existing) return null;

    const titles = [
      "Illustration: hiring notice",
      "Illustration: filing notice",
      "Illustration: stack notice",
    ];
    const quotes = [
      "Sample text only. This is not a job-board listing.",
      "Sample text only. This is not a registry filing.",
      "Sample text only. This is not a DNS observation.",
    ];
    const sources: ("platsbanken" | "bolagsverket" | "technographic")[] = [
      "platsbanken",
      "bolagsverket",
      "technographic",
    ];

    const idx = Math.floor(Math.random() * titles.length);
    const source = sources[idx];
    const title = titles[idx];
    const quote = quotes[idx];

    const previous = [...existing.deltas].reverse().find((d) => d.source === source);
    const deltaResult = detectContentDelta(
      orgNr,
      source,
      title,
      quote,
      previous?.hash ?? null,
      previous?.newValue ?? null,
      "",
      0.5
    );

    if (!deltaResult.delta) return null;

    return this.ingestDelta(orgNr, deltaResult.delta, {
      financial: 0.85,
      hiring: 0.90,
      tech: 0.80,
    });
  }

  public subscribe(listener: WatchlistListener): () => void {
    this.listeners.add(listener);
    listener(this.getAccounts());
    return () => {
      this.listeners.delete(listener);
    };
  }

  public clear(): void {
    this.accounts.clear();
    this.persist();
  }
}

export const watchlistStore = new WatchlistStoreManager();
