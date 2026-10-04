"use client";

import { useEffect, useState, useCallback } from "react";
import type { LeadDisposition } from "./workflowTypes";

const STORAGE_KEY = "phiuto_lead_dispositions_v1";

export function useSessionDisposition() {
  const [dispositions, setDispositions] = useState<Record<string, LeadDisposition>>({});

  // SSR hydration safe initial load
  useEffect(() => {
    try {
      const saved = window.sessionStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (typeof parsed === "object" && parsed !== null) {
          setDispositions(parsed);
        }
      }
    } catch {
      // In private browsing or restricted environments, keep memory state
    }
  }, []);

  const setDisposition = useCallback((leadId: string, status: LeadDisposition | null) => {
    setDispositions((prev) => {
      const next = { ...prev };
      if (status === null) {
        delete next[leadId];
      } else {
        next[leadId] = status;
      }

      try {
        window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Storage quota exceeded or disabled
      }
      return next;
    });
  }, []);

  return {
    dispositions,
    setDisposition,
  };
}
