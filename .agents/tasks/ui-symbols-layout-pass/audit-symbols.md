# Symbols audit

Build: production (`vite build` + `vite preview`), port 28173, e2e API 28100 with its own database. 184 screenshots in `screenshots/before/<route>-<state>-<width>.png` (widths 1280, 1440, 1920, 768; secondary states at 1440 and 768). Raw DOM data: `measurements/measurements.json`, `measurements/focus-walks.json`. Paths below are relative to `apps/web/src`; `S:` names a screenshot stem.

Capture gaps: the Studio draft review/approve states, the invalid-CSV state beyond the file-upload message, and the Studio draft with a local model did not complete (selector timeout or no model); the studio mapping screens are covered by `studio-mapping-*`. The `compile-refusal` shot shows the raised-reserves form; the compiler refusal message itself did not appear within the wait.

Reading of the request: "basic or default symbols" means anything that still looks like the browser or stock library rather than the product's own icon set. The previous pass replaced text glyphs with lucide icons plus six custom brand icons, so most remaining defaults are native form controls, a few generic lucide icons standing in for domain concepts, unicode used as separators, and the favicon.

## A. Browser-default controls

| # | Where | Selector / file | Screenshot | Proposed replacement |
|---|---|---|---|---|
| A1 | Scenario switch and "New scenario" in header | `components/scenario-switcher.tsx:37,41` `select.h-8.max-w-48`, `appearance:auto` | S: `index-empty-1440`, `header-select-focus-1440` | Use the existing shadcn `ui/select.tsx` (Radix) with a vault-stack icon for scenario switch and a plus-in-sheet icon for create; keeps the chevron the app already uses elsewhere |
| A2 | Network editor: Kind and Vault selects (12 and 9 per page) | `components/network-editor.tsx:167,225` `select.h-8` | S: `network-empty-1440`, `network-sample-csv-1440` | Radix select with option icons: vault (brand vault icon), reserve store (lock-box) and batch icon |
| A3 | Blueprint editor selects (objective, question type, cognitive level) | `components/blueprint-editor.tsx:63-69` | S: needs Edit blueprint open (not captured; same class as A2) | Radix select; objective icon from the brand set |
| A4 | Explore exposure type select | `components/resilience-lab.tsx:41` `select#simulation-type` | S: `compile-compiled-1440` | Radix select with leak/vault/batch/centre icons per option |
| A5 | Policy comparison mode select | `components/policy-comparison.tsx:24` | S: `compile-explored-1440` | Radix select |
| A6 | Matched-paper candidate and form selects | `components/matched-paper.tsx:25,26` | S: `forensics-photo-result-1440` | Radix select |
| A7 | Native checkboxes: compile Compare column, Balance structure, assumptions (reserve checks), source mapping, "already sat", exposure items | `components/print-room.tsx:69`, `compile.tsx:96`, `assumptions.tsx:10`, `source-mapping.tsx:33`, `routes/forensics.tsx:270`, `resilience-lab.tsx:43` | S: `compile-compiled-1440`, `recovery-assumptions-checked-1440`, `studio-mapping-1440`, `forensics-photo-result-1440` | Use the existing `ui/checkbox.tsx`; the Studio mapping checkbox is the blue Chrome default |
| A8 | Native radios in reserve selection | `components/recovery-options.tsx` (`getByRole('radio')`) | S: `recovery-reserve-selected-1440` | Radio group item with reserve-seal icon or a radio card |
| A9 | Datetime-local inputs with the browser calendar glyph and `mm/dd/yyyy, --:-- --` placeholder (US order in a Malaysian product) | `routes/forensics.tsx:91,95`, `recovery.tsx:260-261`, `incident-evidence.tsx:105-106`, `blueprint-editor.tsx:52` | S: `forensics-empty-1440`, `forensics-photo-filled-1440` | Calendar-clock icon button + popover date and time pickers with 24 h display and a clear control; keep MYT label |
| A10 | Number inputs with native spinners | `routes/compile.tsx:93`, `inventory-plan.tsx:68`, `draft-editor.tsx:144`, `network-editor.tsx:243`, `recovery-options.tsx:45`, `dev.local-ai.tsx:80` | S: `network-empty-1440`, `compile-compiled-1440` | Hide spinners (`appearance:textfield`) and add minus/plus step buttons using the same icon set |
| A11 | File inputs (visible as 1px `sr-only` input with a styled label, fine) but the file name chip uses a generic file icon next to a second generic icon | `studio-left.tsx:59`, `network-editor.tsx:360`, `forensics.tsx:86` | S: `studio-sample-filled-1440`, `forensics-empty-1440` | Domain icons: curriculum scroll for curriculum, spreadsheet for network CSV, photo for evidence; drop the duplicate trailing icon (see studio-empty shot, two icons in one row) |
| A12 | Details/summary default triangle | `routes/recovery.tsx:96-97`, `components/draft-editor.tsx:153-154,166-167` | S: `recovery-activated-1440` ("Dependency graph from the manifest") | Hide marker, add a chevron that rotates on `[open]`; use the graph icon for the dependency summary |
| A13 | Textarea resize grip | `components/ui/textarea.tsx` (Studio brief), `studio-mapping` | S: `studio-sample-filled-1440` | `resize-none` or a custom grip; the default diagonal grip is visible bottom-right |
| A14 | Scrollbars: classic `scrollbar-width:auto` on every scroller (root, mapping list `max-h-72`, question list `max-h-[min(34rem,60vh)]`, `pre.max-h-96`) | `style.css` has no scrollbar rules; `components/ui/scroll-area.tsx` exists but is not used for these | S: `studio-mapping-1440`, `compile-compiled-1440` | `scrollbar-width:thin; scrollbar-color: var(--control) transparent` globally, or `ScrollArea` for the lists |
| A15 | Accent colour for any remaining native control | `style.css` (no `accent-color`) | S: `studio-mapping-1440` | `accent-color: var(--ink)` as a safety net |
| A16 | iframe PDF viewer uses the browser's PDF toolbar | `components/print-room.tsx:105`, `studio-preview.tsx` | S: `compile-pdf-tab-1440` | Keep, but add `#toolbar=0` equivalent and own page controls, or leave as an explicitly generated paper with a paper icon header |

## B. Favicon and placeholder

| # | Where | Detail | Screenshot | Proposed |
|---|---|---|---|---|
| B1 | `public/favicon.svg` | 1-line SVG whose only content is an embedded 2172x724 PNG `<image>` of the wide wordmark; at 16 px it renders as an unreadable smear and the file is a bitmap, not a vector | no UI shot (tab strip); `routes/__root.tsx:13` links it | Draw a square vector mark from the brand: shield with leak crack or the vault-and-key brand icon, 32x32 viewBox, plus `apple-touch-icon` PNG |
| B2 | `<title>` has an interpunct: `AntiBocor · Examination resilience` | `routes/__root.tsx:13` | none | Plain hyphen-free `AntiBocor: Examination resilience` or drop the separator |
| B3 | Empty state placeholders for evidence viewer and atlas | `forensics-empty-1440`: dashed drop zone with a generic upload arrow | S: `forensics-empty-*` | Photo-with-crosshair icon |

## C. Generic lucide icons standing in for domain concepts

| # | Where | Icon now | Screenshot | Domain symbol proposed |
|---|---|---|---|---|
| C1 | Stage navigation, Author | diamond/pen-like glyph | `index-compiled-1440` | custom "question family" icon (stacked variants) |
| C2 | Detect | file-search | same | magnifier over leaked paper |
| C3 | Compile | stacked files | same | papers fanning from one blueprint |
| C4 | Recover | history clock | same | shield with return arrow |
| C5 | Header Reset | `RotateCcw` (generic) | `header-reset-dialog-1440` | reset-to-preset icon (sheet with return) |
| C6 | Duplicate | `Copy` | `index-compiled-1440` | duplicate scenario (vault stack with plus) |
| C7 | Language switch | text "EN / BM" only, no globe/language icon | `index-empty-1440` | language icon + flag-neutral label; keep EN/BM text |
| C8 | "Server model unavailable" stamp | `CircleAlert` | `index-empty-1440` | model/chip with slash |
| C9 | Vault cards in atlas | one generic safe/vault icon for all three vaults and a padlock for reserve | `index-compiled-1440` | vault per region is fine; the reserve store should use the reserve brand icon, centres need a centre icon (they show a people glyph in the total row) |
| C10 | Batch total row | `Users` glyph (candidates) | `index-compiled-1440` | candidate icon |
| C11 | Incident timeline: small hollow circles as bullets, five generic icons | `recovery-activated-1440` | evidence, match, scope, plan proposed, plan applied icons from brand set; the circle bullets are default markers |
| C12 | Forensic run list: identical green check circles for all ten steps | `forensics-photo-result-1440` | per-step icon: scan, decode, OCR, OpenCV, match, semantic, fuse, history, save |
| C13 | Forensic lead cards and scope options (this question / family / paper / storage site) | no icons, text only | `forensics-photo-result-1440` | question, family, paper, vault icons so scope reads at a glance |
| C14 | Status stamps (Sealed, Resolved, Reserve active, Unsaved, All rows clean, Investigating) | mixed: some with icons, `SEALED` and `UNSAVED` plain text | `index-compiled-1440`, `network-sample-csv-1440` | each stamp gets its state icon (seal, check-shield, reserve) |
| C15 | Download buttons (incident report, distribution package, validation) | same download glyph for three different artefacts | `recovery-activated-1440`, `compile-compiled-1440` | report, package, validation icons |
| C16 | Toasts | `CircleCheck` for success, nothing distinct for refusal/warning | `index-compiling-toast-1440`, `recovery-activated-toast-1440` | success, refusal and warning icons from `ui/sonner.tsx` |
| C17 | Paper tabs: "4 questions" / "PDF", marking scheme, validation | `compile-compiled-1440` | tab icons: list, PDF, key |
| C18 | Add site / Add batch / Add centre | `+` glyph, and "Add centre" shows `+` as text-width glyph with no icon element | `network-sample-csv-1440` | vault+, batch+, centre+ |
| C19 | Trash icon identical on every row | `network-sample-csv-1440` | keep but add confirmation; tooltip |
| C20 | Compare checkbox column in the papers table | native checkbox, header "Compare" | `compile-compiled-1440` | scale/compare icon column header |

## D. Unicode punctuation used as decoration

| # | Character | Where (from DOM scan) | Screenshot | Proposed |
|---|---|---|---|---|
| D1 | `·` (interpunct) in 64 of 184 states: footer, sitting folio `{code} · {time} MYT`, stat captions (`6 usable · 1 per paper`, `4 sites · 1 reserve store`, `3 batches · 3,560 candidates`), table cells (`Shared paper · Perak vault 01`), evidence row (`completed · …`), `Paper not yet sat · first seen unknown`, `Question 2 on the Selangor paper · Selangor paper` | `components/shell.tsx:74`, `footer`, `network-editor.tsx`, `print-room.tsx`, `matched-paper.tsx`, `incident-evidence.tsx:101` | S: `index-empty-1440`, `network-sample-csv-1440`, `forensics-photo-result-1440` | Replace with flex gap + 1px divider element or an icon-led metadata item (clock for time, vault for site) |
| D2 | `≥` | `compile.tsx` inventory table header "Need ≥" | `compile-compiled-1440` | label "Need" with a minimum icon or tooltip |
| D3 | `≤`, `≥` | `routes/dev.local-ai.tsx` threshold lines (dev only) | `dev-local-ai-empty-1440` | optional; dev route |
| D4 | `—` | "— nothing has been applied", compromised-reserves `—` | `network-invalid-csv-1440`, `recovery-activated-1440` | em dash as empty value: use a muted "none" icon or text |
| D5 | `…` | truncated source chunks and stems | `studio-mapping-1440` | CSS line-clamp with fade instead of literal ellipsis |
| D6 | `§` | `§1 Persamaan…` curriculum standards | `studio-mapping-1440`, `studio-empty-1440` | standard-reference icon/badge, keep numeral |
| D7 | `/` as the bilingual separator | `Persamaan linear … / Linear equations …` | `studio-mapping-1440` | two lines with language chips (MS, EN) |
| D8 | `→` drawn as arrow icon in revised assignment is fine, but the `Selangor paper → Reserve 1` mixes strikethrough text and arrow | `recovery-activated-1440` | replacement icon (swap) |
| D9 | `+760 candidates, not counted` leading plus sign as decoration | `recovery-activated-1440` | uncertain-exposure icon |
| D10 | `[3 markah / marks]` brackets in question text | `compile-compiled-1440` | marks badge |
| D11 | `×`, `ⁿ` none found in rendered text; math uses KaTeX | n/a | n/a |

## E. List and bullet defaults

No visible `list-style` bullets were found (DOM scan: zero `li` with a default marker). The Tailwind reset hides them. The only list-like defaults are the hollow circle bullets in the incident timeline (C11) and the `ol` numerals "1." to "4." in the paper question list, rendered as plain numerals (`compile-compiled-1440`): replace with a numbered marker badge.

## F. Broken or generic empty and error states

| # | State | Screenshot | Finding | Proposed |
|---|---|---|---|---|
| F1 | API down | `index-error-api-down-1440` | message with no illustration or icon beyond stock | server-unreachable icon with retry |
| F2 | Compile with no papers | `compile-empty-1440` | blank panel, no symbol | blueprint-to-papers illustration icon |
| F3 | Recovery with no incident | `recovery-no-incident-1440` | text only | shield/leak-free icon |
| F4 | Studio evidence/draft panes with no content | `studio-empty-1440` | blank areas | per-pane empty icons |
| F5 | 500 on compile | `compile-error-500-1440` | generic error text | error icon + retry |

## Counts

Native controls: 6 select sites (A1-A6), 6 checkbox sites (A7), 1 radio group (A8), 5 datetime sites (A9), 6 number sites (A10), 3 file sites (A11), 3 details (A12), 1 textarea grip, global scrollbar and accent, plus the favicon and title. Generic icons for domain concepts: 20 (C1-C20). Unicode decoration: 10 patterns (D1-D10); `·` alone appears in 64 states.
