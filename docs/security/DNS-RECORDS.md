# DNS records for phiuto.com: what is missing, and the records to add

> **DRAFT 2026-10-06.** Read from public DNS with `dig` today; nothing has been changed. Owner: founder. Only you can do this: the zone is on **Cloudflare** (nameservers `martin.ns.cloudflare.com` and `zelda.ns.cloudflare.com`), not on Vercel, and nothing in this repo or session holds a Cloudflare credential. Covers the plan's DNS items (SPF, DMARC, CAA, DNSSEC) and the mailbox `security.txt` needs.

## What is published today (measured 2026-10-06)

| Name | Today | Reading |
|---|---|---|
| `phiuto.com` A | `64.29.17.65`, `216.198.79.65` | Vercel's addresses, **not** proxied by Cloudflare. Keep it that way. |
| `www.phiuto.com` | CNAME `5546a674050e6055.vercel-dns-017.com` | Vercel. |
| MX | none | The domain accepts no mail. |
| TXT (SPF) | none | Anyone can send mail "from" `@phiuto.com` and no receiver is told to reject it. |
| `_dmarc` | none | Same: receivers have no policy to apply. |
| CAA | none | Any certificate authority may issue for the domain. |
| DNSKEY (DNSSEC) | none | Answers are not signed. |
| `/.well-known/security.txt` | HTTP 404 | There is nowhere to report a vulnerability. |

The first two rows of the problem matter most: a visitor who gets a "Phiuto" e-mail has nothing to check it against, and a spoofed message from the product's own domain is the cheapest phishing a scout's audience will ever see.

## Decide first: will phiuto.com receive mail?

The `security.txt` contact needs an address that works. Two ways, and the records differ:

**Option 1, no mail on this domain at all.** Put a mailbox you already own (any provider) in `security.txt` as the contact. Then publish:

| Type | Name | Value |
|---|---|---|
| TXT | `@` | `v=spf1 -all` |
| TXT | `_dmarc` | `v=DMARC1; p=reject; sp=reject; adkim=s; aspf=s` |
| MX | `@` | priority `0`, target `.` (a "null MX", RFC 7505: optional; if Cloudflare's form refuses a bare dot, skip it, SPF and DMARC already do the work) |

**Option 2, a role mailbox on the domain (recommended: `security.txt` then names `security@phiuto.com`).** Cloudflare Email Routing is free and forwards to the inbox you already read. Turn it on under Email, add `security@phiuto.com` (and `dmarc@phiuto.com` if you want DMARC reports) and verify the destination. It creates its own MX records and an SPF record: **read what it created**, then change its SPF ending from `~all` to `-all` so the policy is a refusal, and publish:

| Type | Name | Value |
|---|---|---|
| TXT | `_dmarc` | `v=DMARC1; p=reject; sp=reject; adkim=s; aspf=s; rua=mailto:dmarc@phiuto.com` |

Email Routing receives and forwards; it does not send. Replying to a researcher from your own address is fine, but a reply sent *as* `security@phiuto.com` from a mail client will fail DMARC unless you also set up a sending service for the domain.

**If any service sends mail as `@phiuto.com` today** (a newsletter tool, a form, a calendar), do not publish `-all` or `p=reject` until that service is in the SPF record and signs with DKIM. As far as this repository shows, nothing does: Phiuto sends no e-mail, and nothing on the site sends mail: no form, no sign-up, no email capture (the scout asks for a website, not an address).

## CAA: optional, and the one record that can hurt later

```
phiuto.com.  CAA  0 issue "letsencrypt.org"
phiuto.com.  CAA  0 issuewild ";"
```

Vercel obtains certificates from Let's Encrypt (Vercel's SSL documentation, read 2026-10-06), so this keeps issuance to the authority that is already in use and forbids wildcard certificates, which nothing here needs. **Two cautions.** A CAA that omits the authority actually issuing fails at the *next renewal*, weeks from now, not today: afterwards check that the domain still shows a valid configuration on its Vercel page. And the API host, when it exists (`DEPLOY.md` step 5), uses Caddy, which asks Let's Encrypt first and falls back to ZeroSSL: if you want that fallback, add `0 issue "sectigo.com"`. If you would rather not take the risk, leave CAA out; it narrows who may issue, it does not stop anything that is happening today.

## DNSSEC: needs the registrar

Cloudflare, DNS, Settings, enable DNSSEC, then copy the DS record to **the registrar**. Vercel lists the registrar as "third party", so only you know where that is. Skip until you do: a half-finished DNSSEC setup (a DS record the zone does not answer for) takes the whole domain offline.

## Do not change

- The apex and `www` stay **DNS only** (grey cloud). Proxying them puts Cloudflare in front of Vercel's certificate issuance.
- The API name, when it exists, must also be **DNS only** (`DEPLOY.md`, step 5): the egress and rate-limit design assumes visitors reach the server's own address.

## Check it

```bash
dig +short TXT phiuto.com                 # "v=spf1 -all" (option 1) or the Cloudflare include with -all (option 2)
dig +short TXT _dmarc.phiuto.com          # the DMARC line
dig +short MX phiuto.com                  # empty, "0 ." or Cloudflare's three routes
dig +short CAA phiuto.com                 # if you added it
curl -s -o /dev/null -w '%{http_code}\n' https://phiuto.com/        # still 200
```

Set the TTL to 300 seconds while you test and 3600 afterwards. To undo any record, delete it; DNS caches follow within the TTL. Then fill in `security.txt.DRAFT` with the address and follow `frontend/` item 9 of `docs/superpowers/specs/2026-10-05-security-frontend-handoff.md`.
