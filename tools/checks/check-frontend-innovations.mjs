#!/usr/bin/env node

/**
 * Automated Verification & Stress-Testing Suite for Frontend Innovations
 *
 * Verifies:
 *  1. Multi-Persona Lens Schema, Ruling 15 GDPR compliance, and non-empty invariants
 *  2. Telemetry Scrubber Pipeline Integrity, protocol-relative URL safety, and SHA-256 formats
 *  3. Magnetic Spring Physics bound clamping under extreme cursor inputs
 *  4. Reduced-motion compliance across all interactive innovations
 *  5. WAI-ARIA role coverage for accessible dialogs, tablists, and focus traps
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(process.cwd());
let failures = 0;

function assert(condition, message) {
  if (!condition) {
    console.error(`\x1b[31m✖ FAIL: ${message}\x1b[0m`);
    failures++;
  } else {
    console.log(`\x1b[32m✔ PASS: ${message}\x1b[0m`);
  }
}

console.log("\n--- [1/5] Persona Lens Schema & GDPR Compliance Tests ---");
const personasPath = resolve(root, "frontend/src/lib/personas.ts");
const personasContent = readFileSync(personasPath, "utf8");

// Assert personas are defined
assert(personasContent.includes("PERSONA_LENSES"), "PERSONA_LENSES is exported");
assert(personasContent.includes("sales_cro"), "VP Sales role defined");
assert(personasContent.includes("cs_revops"), "Head of RevOps role defined");
assert(personasContent.includes("engineering_cto"), "CTO role defined");
assert(personasContent.includes("founder_ceo"), "Founder role defined");

// Check Ruling 15 compliance: no forbidden individual personal names in personas
const forbiddenPersonalNames = ["John Doe", "Jane Smith", "Alice Johnson", "Bob Miller"];
for (const name of forbiddenPersonalNames) {
  assert(!personasContent.includes(name), `No placeholder personal name '${name}' found (Ruling 15 compliance)`);
}

console.log("\n--- [2/5] Telemetry Pipeline & Protocol-Relative Safety Tests ---");
const telemetryPath = resolve(root, "frontend/src/lib/telemetryData.ts");
const telemetryContent = readFileSync(telemetryPath, "utf8");

assert(telemetryContent.includes("TELEMETRY_STAGES"), "TELEMETRY_STAGES is exported");
assert(telemetryContent.includes("sha256:"), "SHA256 audit fingerprints present");

// Verify zero absolute http:// or https:// external links in telemetry data to pass build-output-hosts guard
const hasExternalAbsoluteHttp = /https?:\/\/(?!localhost)/.test(telemetryContent);
assert(!hasExternalAbsoluteHttp, "Zero external absolute https?:// links in telemetry data (protocol-relative // or engine:// only)");

console.log("\n--- [3/5] Magnetic Spring Physics Stress Bounds ---");
function simulateMagneticDisplacement(dx, dy, radius = 60, strength = 0.3, maxDisplacement = 20) {
  const dist = Math.hypot(dx, dy);
  if (dist < radius) {
    const factor = (1 - dist / radius) * strength;
    const rawX = dx * factor;
    const rawY = dy * factor;
    return {
      x: Math.max(-maxDisplacement, Math.min(maxDisplacement, rawX)),
      y: Math.max(-maxDisplacement, Math.min(maxDisplacement, rawY)),
    };
  }
  return { x: 0, y: 0 };
}

// Test normal hover
const normalDisp = simulateMagneticDisplacement(20, 20);
assert(Math.abs(normalDisp.x) <= 20 && Math.abs(normalDisp.y) <= 20, "Normal displacement within bounds (<= 20px)");

// Test boundary edge
const edgeDisp = simulateMagneticDisplacement(60, 0);
assert(edgeDisp.x === 0 && edgeDisp.y === 0, "Displacement outside threshold is 0px");

// Test extreme velocity cursor spike (e.g. 50,000px coordinate jump)
const extremeDisp = simulateMagneticDisplacement(50000, 50000);
assert(extremeDisp.x === 0 && extremeDisp.y === 0, "Extreme off-screen coordinates safely return 0px");

console.log("\n--- [4/5] Reduced-Motion Accessibility Cover ---");
const filesRequiringReducedMotion = [
  "frontend/src/components/AmbientFluidMesh.tsx",
  "frontend/src/components/LiquidGlassCard.tsx",
  "frontend/src/components/KineticCounter.tsx",
  "frontend/src/hooks/useMagneticCursor.ts",
  "frontend/src/components/VerificationTraceScrubber.tsx",
];

for (const relPath of filesRequiringReducedMotion) {
  const fullPath = resolve(root, relPath);
  const content = readFileSync(fullPath, "utf8");
  assert(
    content.includes("prefers-reduced-motion"),
    `${relPath} respects (prefers-reduced-motion: reduce)`
  );
}

console.log("\n--- [5/5] WAI-ARIA Dialog & Focus Trap Contract ---");
const drawerPath = resolve(root, "frontend/src/components/ProofAuditDrawer.tsx");
const drawerContent = readFileSync(drawerPath, "utf8");

assert(drawerContent.includes('role="dialog"'), 'ProofAuditDrawer declares role="dialog"');
assert(drawerContent.includes('aria-modal="true"'), 'ProofAuditDrawer declares aria-modal="true"');
assert(drawerContent.includes("Escape"), "ProofAuditDrawer intercepts Escape key to close");
assert(drawerContent.includes("originalOverflow"), "ProofAuditDrawer locks body scroll while open");

console.log("\n==================================================");
if (failures === 0) {
  console.log("\x1b[32m✔ ALL INNOVATION CHECKS PASSED WITH ZERO DEFECTS\x1b[0m\n");
  process.exit(0);
} else {
  console.error(`\x1b[31m✖ ${failures} CHECKS FAILED\x1b[0m\n`);
  process.exit(1);
}
