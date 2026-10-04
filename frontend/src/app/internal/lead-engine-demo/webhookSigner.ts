/**
 * webhookSigner.ts
 *
 * Cryptographic HMAC-SHA256 request signing and verification.
 * Adheres to modern webhook security standards (Stripe/GitHub style):
 * `X-Phiuto-Signature-256: t=1728000000,v1=9b1c7a4...`
 *
 * Isomorphic: uses Web Crypto (crypto.subtle) in modern browsers and Node 18+.
 * Zero external dependencies.
 */

export function hexToBytes(hex: string): Uint8Array {
  const bytes = new Uint8Array(hex.length / 2);
  for (let i = 0; i < bytes.length; i++) {
    bytes[i] = parseInt(hex.substring(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

/**
 * Converts an ArrayBuffer into a lowercase hex string.
 */
function bytesToHex(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let hex = "";
  for (let i = 0; i < bytes.length; i++) {
    hex += bytes[i].toString(16).padStart(2, "0");
  }
  return hex;
}

/**
 * Generates an HMAC-SHA256 signature for a payload with a given timestamp.
 */
export async function signWebhookPayload(
  secret: string,
  payloadJson: string,
  timestamp: number = Math.floor(Date.now() / 1000)
): Promise<{
  readonly signatureHeader: string;
  readonly signature: string;
  readonly timestamp: number;
}> {
  const encoder = new TextEncoder();
  const keyData = encoder.encode(secret);
  const dataToSign = encoder.encode(`${timestamp}.${payloadJson}`);

  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new Error("Web Crypto API (subtle) is not available in this environment");
  }


  const cryptoKey = await subtle.importKey(
    "raw",
    keyData,
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );

  const signatureBuffer = await subtle.sign("HMAC", cryptoKey, dataToSign);
  const signatureHex = bytesToHex(signatureBuffer);

  const header = `t=${timestamp},v1=${signatureHex}`;

  return {
    signatureHeader: header,
    signature: signatureHex,
    timestamp,
  };
}

/**
 * Constant-time string comparison to prevent side-channel timing attacks.
 */
export function timingSafeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) {
    return false;
  }
  let result = 0;
  for (let i = 0; i < a.length; i++) {
    result |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return result === 0;
}

/**
 * Verifies an incoming webhook signature and checks against replay attacks.
 * Rejects payloads if timestamp is older than maxClockDriftSeconds (default 300s / 5min).
 */
export async function verifyWebhookSignature(
  secret: string,
  payloadJson: string,
  signatureHeader: string,
  maxClockDriftSeconds: number = 300,
  currentTimestamp: number = Math.floor(Date.now() / 1000)
): Promise<{
  readonly valid: boolean;
  readonly reason?: string | undefined;
}> {
  if (!signatureHeader || !signatureHeader.includes(",")) {
    return { valid: false, reason: "Malformed signature header" };
  }

  const parts = signatureHeader.split(",");
  let tPart: string | null = null;
  let v1Part: string | null = null;

  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith("t=")) tPart = trimmed.substring(2).trim();
    if (trimmed.startsWith("v1=")) v1Part = trimmed.substring(3).trim().toLowerCase();
  }

  if (!tPart || !v1Part || !/^\d+$/.test(tPart) || !/^[0-9a-f]{64}$/.test(v1Part)) {
    return { valid: false, reason: "Missing timestamp or v1 signature component" };
  }

  const timestamp = Number(tPart);

  // Check clock drift / replay window
  if (Math.abs(currentTimestamp - timestamp) > maxClockDriftSeconds) {
    return { valid: false, reason: "Timestamp exceeds maximum replay window tolerance" };
  }

  // Re-compute expected signature
  const expected = await signWebhookPayload(secret, payloadJson, timestamp);

  if (!timingSafeEqual(expected.signature, v1Part)) {
    return { valid: false, reason: "HMAC signature mismatch" };
  }

  return { valid: true };
}
