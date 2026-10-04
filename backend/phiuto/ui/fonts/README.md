# Fonts

The lead engine's UI sets type in the same two faces as the marketing site, served from this
folder because the server's CSP (`default-src 'self'`) refuses Google Fonts and `data:` fonts.

| File | Face | Axes | Subset |
|---|---|---|---|
| `literata-var.woff2` | Literata, roman | `opsz` 7–72, `wght` 200–900 | latin |
| `literata-italic-var.woff2` | Literata, italic | `opsz` 7–72, `wght` 200–900 | latin |
| `schibsted-grotesk-var.woff2` | Schibsted Grotesk, roman | `wght` 400–900 | latin |

Literata sets the claims (headings, lead prose); Schibsted Grotesk is the checker (interface, notes,
tables). `app.css` declares them with `@font-face`, `font-display: swap` and the latin
`unicode-range` of the source CSS, which covers Swedish (å, ä, ö). Characters outside it fall back
to the system serif or sans. `index.html` preloads the two roman files.

## Source

Google Fonts, downloaded through `next/font/google` by the marketing site (`frontend/src/app/layout.tsx`)
and copied unmodified from its build output. To refresh them, take the `latin` files named in that
build's `@font-face` rules; each must stay under 512 KiB (the supply-chain guard warns above that).

## Licence

Both families are licensed under the SIL Open Font License, Version 1.1:
<https://openfontlicense.org>. The licence permits bundling and redistributing the fonts with
software, provided they are not sold on their own and the copyright notice and licence travel with
them. The notices embedded in the files (their `name` table) read:

- Literata: Copyright 2017 The Literata Project Authors (https://github.com/googlefonts/literata)
- Schibsted Grotesk: Copyright 2023 The Schibsted-Grotesk Project Authors (https://github.com/schibsted/schibsted-grotesk)
