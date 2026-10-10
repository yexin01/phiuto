"use client";

import { Component, Suspense, lazy, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { VISUALLY_HIDDEN } from "../ui";
import { COPY, COULD_NOT_LOAD, OPENING_ASSISTANT } from "./copy.ts";
import type { DockSignal } from "./dockShared.ts";
import { Launcher } from "./Launcher";

/**
 * A dock chunk that cannot load (offline, or a deploy replaced it) must cost the visitor the assistant and nothing else:
 * without a boundary here the error reaches app/error.tsx and replaces the whole /scout page.
 */
class DockBoundary extends Component<{ onFail(): void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }
  override componentDidCatch(): void {
    this.props.onFail();
  }
  override render(): ReactNode {
    return this.state.failed ? null : this.props.children;
  }
}

/** Requested on the first open only: the registry stays in the main bundle, the dock does not. */
const Dock = lazy(() => import("./AgentDock"));

/**
 * Mounted by the scout layout, and only when the build flag is on: the layout (a server component) reads
 * `AGENT_OPEN`, so the flag-off pages REQUEST none of the agent's code. The build still emits the agent's chunks as static
 * files (finding FE0b-F1, an open founder decision): they are not requested, not absent.
 */
export function AgentMount() {
  const [open, setOpen] = useState(false);
  const [requested, setRequested] = useState(false);
  const [unseen, setUnseen] = useState(false);
  const [offline, setOffline] = useState(false);
  const [broken, setBroken] = useState(false);
  const [ready, setReady] = useState(false);
  const [host, setHost] = useState<HTMLElement | null>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const openNow = useRef(false);
  const focusBack = useRef(false);

  // the dock is a landmark of its own, after main: a node of the document body, never inside main
  useEffect(() => {
    const el = document.createElement("div");
    el.setAttribute("data-agent-host", "");
    document.body.appendChild(el);
    setHost(el);
    return () => el.remove();
  }, []);

  // the page reserves the panel's width while it is open (the static style block reads this attribute)
  useEffect(() => {
    openNow.current = open;
    const root = document.documentElement;
    if (open) {
      root.setAttribute("data-agent-open", "");
    } else {
      root.removeAttribute("data-agent-open");
      if (focusBack.current) {
        focusBack.current = false;
        launcher.current?.focus();
      }
    }
    return () => root.removeAttribute("data-agent-open");
  }, [open]);

  const show = useCallback(() => {
    setRequested(true);
    setUnseen(false);
    setOpen(true);
  }, []);
  const hide = useCallback(() => {
    focusBack.current = true;
    setOpen(false);
  }, []);
  const onFail = useCallback(() => {
    focusBack.current = true;
    setBroken(true);
    setOpen(false);
  }, []);
  const onSignal = useCallback((signal: DockSignal) => {
    if (signal === "ready") setReady(true);
    else if (signal === "not_connected") setOffline(true);
    else if (!openNow.current) setUnseen(true);
  }, []);
  const toggle = useCallback(() => {
    if (open) hide();
    else if (!offline && !broken) show();
  }, [open, offline, broken, hide, show]);

  return (
    <>
      <Launcher
        open={open}
        busy={open && !ready}
        unseen={unseen}
        disabled={offline || broken}
        reason={broken ? COULD_NOT_LOAD : offline ? COPY.notConnected : ""}
        onToggle={toggle}
        buttonRef={launcher}
      />
      {host && requested && !broken
        ? createPortal(
            <DockBoundary onFail={onFail}>
              <Suspense fallback={<p role="status" style={VISUALLY_HIDDEN}>{OPENING_ASSISTANT}</p>}>
                <Dock open={open} onClose={hide} onSignal={onSignal} />
              </Suspense>
            </DockBoundary>,
            host,
          )
        : null}
    </>
  );
}
