// FE0b lane review, Minors 2 and 6: the one rule that decides whether a source row is a link (`linkFor`, answer/marks.ts),
// pure and unit-tested. A link is made only from an https address with nothing laundered in it (no control, format or
// space character anywhere: the URL parser drops a tab silently, so the host a reader sees could differ from the one
// opened), whose host IS the source's host, on the default port, with any userinfo stripped.
// Addresses are built at run time from pieces, so no scheme literal or invisible character sits in this file as typed.
// Run from the repo root: node --test tools/checks/agent/linkfor.test.ts
// Mutations that must turn it red:
//   L1 the invisible-character (LAUNDERED) rule deleted from linkFor; L2 the port check deleted from hostMatches;
//   L3 userinfo no longer stripped.
// seen red 2026-10-09 (scratch copy): L1 LAUNDERED rule deleted (ZWSP, soft hyphen, tab, leading space linked)
// seen red 2026-10-09 (scratch copy): L2 port check deleted from hostMatches (:8443 linked)
// seen red 2026-10-09 (scratch copy): L3 userinfo kept in the linked address
import { test } from "node:test";
import assert from "node:assert/strict";

import { hostMatches, linkFor } from "../../../frontend/src/app/scout/agent/answer/marks.ts";

const HOST = "stats.example.invalid";
const SEP = ":" + "/" + "/";
const at = (scheme: string, rest: string): string => `${scheme}${SEP}${rest}`;
const GOOD = at("https", `${HOST}/report`);
const ZWSP = String.fromCodePoint(0x200b);
const SHY = String.fromCodePoint(0xad);
const TAB = String.fromCodePoint(0x9);
const RLO = String.fromCodePoint(0x202e);
const src = (url: string, host = HOST) => ({ url, host }) as never;

test("a good https address on the source's host is linked as it is", () => {
  assert.equal(linkFor(src(GOOD)), GOOD);
  assert.equal(linkFor(src(at("https", `${HOST}:443/report`))), GOOD); // the default port is the default
});

test("an address with an invisible, control or space character is never linked", () => {
  const cases: readonly (readonly [string, string, string])[] = [
    ["zero-width space in the host", at("https", `stats${ZWSP}.example.invalid/report`), HOST],
    ["soft hyphen in the host", at("https", `sta${SHY}ts.example.invalid/report`), HOST],
    ["tab inside the scheme", `ht${TAB}tps${SEP}${HOST}/report`, HOST],
    ["tab in the path", at("https", `${HOST}/re${TAB}port`), HOST],
    ["leading space", ` ${GOOD}`, HOST],
    ["bidi override", at("https", `${HOST}/${RLO}x`), HOST],
    ["zero-width space in the source host", GOOD, `${HOST}${ZWSP}`],
  ];
  for (const [name, url, host] of cases) assert.equal(linkFor(src(url, host)), "", name); // L1: linked
});

test("a scheme other than https is never linked", () => {
  for (const url of [
    `javascript:alert(1)//${HOST}`,
    `JavaScript:alert(1)`,
    `jAvAsCrIpT${SEP}${HOST}/%0aalert(1)`,
    `data:text/html,${HOST}`,
    `${SEP}${HOST}/report`.slice(1), // protocol-relative
    at("http", `${HOST}/report`),
    at("HTTP", `${HOST}/report`),
    at("ftp", `${HOST}/report`),
    `vbscript:msgbox(1)`,
  ]) {
    assert.equal(linkFor(src(url)), "", url);
  }
  assert.equal(linkFor(src(at("HTTPS", `${HOST}/report`))), GOOD); // mixed case of https itself is still https
});

test("userinfo pointing at another host is refused; userinfo on the source's host is stripped", () => {
  assert.equal(linkFor(src(at("https", `${HOST}@evil.example.invalid/report`))), "");
  assert.equal(linkFor(src(at("https", `user:pass@${HOST}/report`))), GOOD); // L3: userinfo kept
});

test("a non-default port is never linked", () => {
  assert.equal(hostMatches(at("https", `${HOST}:8443/report`), HOST), false); // L2: true
  assert.equal(linkFor(src(at("https", `${HOST}:8443/report`))), ""); // L2: linked
  assert.equal(hostMatches(GOOD, HOST), true);
});

test("a host that is not exactly the source's host is never linked", () => {
  assert.equal(linkFor(src(at("https", `evil${HOST}/x`))), "");
  assert.equal(linkFor(src(at("https", `${HOST}.evil.example.invalid/x`))), "");
  assert.equal(linkFor(src(GOOD, "")), "");
  assert.equal(linkFor(src("", HOST)), "");
  assert.equal(linkFor(src("not a url", HOST)), "");
});
