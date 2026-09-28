/**
 * Small browser-only helpers shared by the two interactive tools
 * (`SellingTimeCalculator`, `BriefBuilder`).
 *
 * Everything here runs in the visitor's browser and touches no network. That is
 * the site's standing promise — it collects nothing — so the helpers are written
 * to keep it: storage stays on the device, and a share link carries its payload
 * in the URL fragment, the one part of a URL a server never receives.
 *
 * Nothing here runs at import time, so importing it from a server-rendered
 * client component is safe; each function is only called from an event handler
 * or an effect.
 */

/** Copy text. Prefers the async Clipboard API; falls back to a hidden textarea. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Permission denied or insecure context — fall through to the legacy path.
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

/** Save a string as a file, entirely client-side. */
export function downloadText(filename: string, text: string, mime: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: `${mime};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  // Revoke on the next tick — some browsers cancel a download revoked synchronously.
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** localStorage can throw (private mode, blocked site data, quota). Never let it break a page. */
export function readStored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStored(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Storage is a convenience; the tool works without it.
  }
}

export function clearStored(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    // As above.
  }
}

/** base64url of the UTF-8 JSON — safe to put after a `#`. */
export function encodeShare(value: unknown): string {
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** Inverse of `encodeShare`. Returns null for anything that is not valid, never throws. */
export function decodeShare(payload: string): unknown {
  try {
    const b64 = payload.replace(/-/g, "+").replace(/_/g, "/");
    const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}

/**
 * Read `#<name>=<payload>` from the current URL and *consume* it: the fragment
 * is removed from the address bar once read, so it is applied once. Left in
 * place it would outrank the visitor's own later edits on every reload — Reset,
 * then refresh, would bring the old numbers straight back. Returns null when
 * there is no such fragment or it does not decode; never throws.
 */
export function consumeShareHash(name: string): unknown {
  const prefix = `#${name}=`;
  if (!location.hash.startsWith(prefix)) return null;
  const value = decodeShare(location.hash.slice(prefix.length));
  history.replaceState(null, "", `${location.pathname}${location.search}`);
  return value;
}

/** The absolute URL that carries a payload in its fragment. No side effects: the address bar is left alone. */
export function buildShareUrl(name: string, value: unknown): string {
  return `${location.origin}${location.pathname}${location.search}#${name}=${encodeShare(value)}`;
}

/**
 * Print the section that marked itself `data-print-area`, and only when asked.
 *
 * The print CSS hides everything except that area, but only while
 * `body[data-printing]` is set. Without the gate, a visitor's plain Ctrl+P on
 * the page would print a summary of an untouched tool and nothing else. The
 * attribute is cleared on `afterprint`, and on the print media query
 * un-matching, whichever a browser fires — so it cannot linger.
 */
export function printSummary(): void {
  const body = document.body;
  body.dataset.printing = "1";
  const mq = window.matchMedia("print");
  const done = () => {
    delete body.dataset.printing;
    window.removeEventListener("afterprint", done);
    mq.removeEventListener("change", onChange);
  };
  const onChange = () => {
    if (!mq.matches) done();
  };
  window.addEventListener("afterprint", done);
  mq.addEventListener("change", onChange);
  window.print();
}
