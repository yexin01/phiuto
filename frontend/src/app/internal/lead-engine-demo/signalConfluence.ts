/**
 * signalConfluence.ts
 *
 * Pure mathematical models for multi-signal confluence, content hashing,
 * delta change detection, and time-decay half-life modeling.
 *
 * Zero external dependencies, isomorphic (Node.js & browser), 100% deterministic.
 */

import type { DecayStatus, SignalDelta, SignalSource } from "./types/continuous";

/**
 * Fast, deterministic 32-bit FNV-1a hash algorithm.
 * Produces an 8-character hex string from any input string without crypto dependencies.
 */
export function hashContent(input: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < input.length; i++) {
    hash ^= input.charCodeAt(i);
    // 32-bit FNV prime: 16777619
    hash = Math.imul(hash, 0x01000193);
  }
  // Convert unsigned 32-bit integer to hex
  return (hash >>> 0).toString(16).padStart(8, "0");
}

export interface ConfluenceFactors {
  readonly financialSignalScore: number; // 0.0 - 1.0 (Bolagsverket turnover growth, funding)
  readonly hiringSignalScore: number;    // 0.0 - 1.0 (Arbetsförmedlingen tech hiring velocity)
  readonly technographicScore: number;   // 0.0 - 1.0 (Observed cloud/APM stack drift)
}

/**
 * Computes multi-signal confluence score with statutory and market weights.
 *
 * Weights:
 * - Hiring (Platsbanken): 40% (direct leading indicator of active initiative)
 * - Financials (Bolagsverket): 35% (statutory confirmation of capital expansion)
 * - Technographics (HTTP/DNS): 25% (displacement compatibility wedge)
 */
export function calculateConfluenceScore(factors: ConfluenceFactors): number {
  const fin = Math.max(0, Math.min(1, factors.financialSignalScore || 0));
  const hire = Math.max(0, Math.min(1, factors.hiringSignalScore || 0));
  const tech = Math.max(0, Math.min(1, factors.technographicScore || 0));

  const weighted = fin * 0.35 + hire * 0.40 + tech * 0.25;
  return Number(Math.max(0, Math.min(1, weighted)).toFixed(3));
}

/**
 * Maps a numerical confluence score into a canonical DecayStatus window.
 */
export function determineDecayStatus(score: number): DecayStatus {
  if (score >= 0.75) return "fresh";
  if (score >= 0.45) return "active";
  return "cooling";
}

/**
 * Calculates exponential signal decay with category-specific half-life.
 *
 * Half-lives:
 * - platsbanken (job ads): 14 days (hiring windows close quickly)
 * - bolagsverket (annual report): 60 days (statutory filings remain relevant across quarter)
 * - technographic (stack change): 45 days (migration projects last 6-12 weeks)
 * - web_notice: 21 days
 */
export function calculateSignalDecay(
  initialScore: number,
  daysElapsed: number,
  source: SignalSource
): number {
  const safeInitial = Number.isNaN(initialScore) ? 0 : Math.max(0, Math.min(1, initialScore));
  if (Number.isNaN(daysElapsed) || daysElapsed <= 0 || safeInitial === 0) {
    return safeInitial;
  }

  const halfLifeDays: Record<SignalSource, number> = {
    platsbanken: 14,
    bolagsverket: 60,
    technographic: 45,
    web_notice: 21,
  };

  const tau = halfLifeDays[source] || 30;
  const decayFactor = Math.pow(0.5, daysElapsed / tau);
  const currentScore = safeInitial * decayFactor;
  if (!Number.isFinite(currentScore) || currentScore < 0.0005) return 0;

  return Number(Math.max(0, Math.min(1, currentScore)).toFixed(3));
}

/**
 * Detects whether content has experienced a material delta compared to a previous snapshot.
 */
export function detectContentDelta(
  accountOrgNr: string,
  source: SignalSource,
  title: string,
  newContent: string,
  previousHash: string | null,
  previousValue: string | null,
  sourceUrl: string,
  confidence: number = 0.90
): {
  readonly changed: boolean;
  readonly hash: string;
  readonly delta: SignalDelta | null;
} {
  const trimmed = newContent.trim();
  const newHash = hashContent(trimmed);

  if (
    (previousHash !== null && newHash === previousHash) ||
    (previousHash === null && previousValue !== null && previousValue.trim() === trimmed)
  ) {
    return {
      changed: false,
      hash: newHash,
      delta: null,
    };
  }

  const delta: SignalDelta = {
    id: `delta_${accountOrgNr}_${newHash}`,
    accountOrgNr,
    timestamp: new Date().toISOString().replace("T", " ").substring(0, 16),
    source,
    title,
    previousValue,
    newValue: trimmed,
    confidence: Math.max(0.1, Math.min(1, confidence)),
    verbatimQuote: trimmed.length > 140 ? `${trimmed.slice(0, 137)}...` : trimmed,
    sourceUrl,
    hash: newHash,
  };

  return {
    changed: true,
    hash: newHash,
    delta,
  };
}
