---
inclusion: fileMatch
fileMatchPattern: "frontend/src/**"
---
# RebirthProof design system (Project Lazarus)

- **Themes:** `resurrection` (Project Lazarus, default), `dark`, `light`. Same `--rp-*` tokens; never hard-code theme colours in components.
- **Palette (Lazarus):**

  | Token | Colour |
  |---|---|
  | void (`--rp-bg`) | `#06080C` |
  | carbon (`--rp-surface`) | `#10141C` |
  | titanium (`--rp-border`) | `#202735` |
  | ivory (`--rp-fg`) | `#F4EFE7` |
  | ember (`--rp-accent`) | `#FF863A`, with `--rp-on-accent` dark text |
  | antique gold (`--rp-gold`) | `#D6B17B` |
  | spectral green (`--rp-emerald`) | `#48D6A4` |
  | anomaly red (`--rp-crimson`) | `#E66064` |

- **Colour meaning:**
  - Crimson only for real failures and mismatches.
  - Emerald only for measured equality or passing gates.
  - Gold for structure, history and stale or missing states.
  - Spectral blue for waived, mapped or missing-evidence states.
- **Type:**
  - Display uses `.rp-display` (Space Grotesk, Geist, Segoe UI Variable Display fallbacks; no web fonts are downloaded).
  - Body text is 13–16 px. Technical values use mono.
  - Operational screens use 22 px page titles; no giant headings.
- **Shell:** an icon rail (6 workspaces plus Projects) and a contextual navigation panel. Advanced items sit behind an "Advanced (n)" disclosure. Routes and deep links come from `routes.ts`.
- **Primitives (`ui.tsx`):**
  - Button, Badge, Evidence (uses `data-ev`), Panel, Inspector (right-hand context), Cube (`data-cube` state), DiffTable (exact `decDelta`), Terminal, DiffView.
  - `confirmAction`, `promptAction` and `infoDialog`; never `window.prompt` or `window.alert`.
- **Motion:**
  - Only while a real request is in flight (rings, cube turn, conduits), or as a one-time transition on a real state change.
  - The idle UI does not animate.
  - Every animation is disabled under `prefers-reduced-motion`.
- **Truthfulness:** visuals must reflect API data.
  - No aggregate correctness percentage.
  - Recorded evidence is labelled with its age and freshness.
  - Ancestry is drawn only from recorded `parent_id` and `rollback_of`.
  - The lock opens only when the gates report `ready`.
