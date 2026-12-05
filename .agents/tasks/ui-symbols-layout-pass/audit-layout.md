# Layout audit

Same capture as `audit-symbols.md`: production build, 184 screenshots in `screenshots/before/<route>-<state>-<width>.png` at 1280, 1440, 1920 and 768. Measurements come from `measurements/measurements.json` (per state and width) and `measurements/focus-walks.json` (Tab walk, 44 stops per page at 1440 and 768). Paths are relative to `apps/web/src`. Target scale: 8 px grid (4 px for dense table cells), one control height per size, 40 px minimum tap targets.

## Measured baselines

- Control heights present at 1440 (button count across all states): 16, 20, 24, 29, 32, 34, 36, 40, 44, 46, 48, 60, 64 px. Intended set is 32 (sm), 40 (default), 48 (lg).
- Spacing values off the 4 px grid, with counts of states: `gap 6px` (64), `padding 10px` (64), `padding 2px/3px/6px`, `margin 13px`. 12 px and 6 px dominate inside cards (`index-compiled-1440`: gap 6px x24, 12px x7, 8px x35, 24px x5, 20px x1, 16px x4).
- Card padding at 1440: 20/20 (48 cards), 0/0 (90, table and header-led cards), 16/0 (10). Studio, Network and Compile cards mix `p-5`, `p-4`, `p-6` and `px-5 py-4`.
- Text under 12 px in 4 sizes: 11 px (232 text nodes), 10.5 px (29), 10 px (18), 9.5 px (15).
- Horizontal overflow: `network-invalid-csv` +458 px at 1440 and +106 px at 768; `recovery-activated`, `recovery-activated-bm`, `compile-reserve-paper` +123 px at 768. All other states 0.
- Header height: 138 px at 1440 and 1920, 188 px at 1280, 193 px at 768 (wraps to 3 rows).
- Contrast below AA: only `rgb(116,127,123)` on `rgb(255,254,248)` = 4.1:1 for the inactive paper tab (needs 4.5). Everything else passes in the sampled text.

## Header and navigation

| # | Issue | Where / selector | Viewport | Screenshot | Proposed fix |
|---|---|---|---|---|---|
| L1 | Header wraps to two rows: language switch and Reset drop below the scenario controls, leaving the right half of row 1 empty and the sitting/scenario/model status line floating; the "Server model unavailable" stamp is rotated and misaligned with the 32 px controls | `components/shell.tsx:25-33` (`header > div.flex-wrap`) | 1440 with a long sitting folio, 1280, 768 | `index-compiled-1440`, `index-empty-1280`, `index-empty-768` | Two fixed rows: row 1 brand + stage nav + language + reset; row 2 context (sitting, scenario, candidates, model). Use `grid-cols-[auto_1fr_auto]`; no `flex-wrap` on controls |
| L2 | Header controls are 32 px tall (selects, Duplicate, EN, BM, Reset) | `components/scenario-switcher.tsx:10`, `shell.tsx:109-131` | all | `index-empty-1440` | `h-10` (40) for header controls; EN/BM pill 40 with 2 px inner padding |
| L3 | Stage nav items have different heights and baselines: items with a sub-label (Author, Compile, Detect: "not compiled", "1 under review") sit 9 px lower than Control room and Network, so labels do not share a baseline; chevrons float between | `shell.tsx:143-160` `ol.grid-cols-3 sm:flex` | 1440 | `studio-empty-1440`, `compile-compiled-1440` (compare y=97 vs y=106) | Fixed 56 px row, `items-center`, sub-label in the same line as a badge or under a reserved line height for every item |
| L4 | Gaps between nav items uneven: `[16,16,0,0,0]` px | same | 1440 | `index-empty-1440` | One `gap-2` and separators as `aria-hidden` elements; or remove chevrons and use `border-l` |
| L5 | Stage nav tabs have only one with `aria-current` underline; "Control room" and "Network" are unnumbered while 1-4 are numbered, so the numbered sequence starts mid-bar | same | all | `index-compiled-1440` | Split into two groups: pages (Control room, Network) and workflow (1-4) with a visible divider |
| L6 | Skip link and `AntiBocor` logo link are the first two Tab stops; the focus-walk records them reappearing as "jumped back" after the last control (focus wraps) on 8 pages | `shell.tsx:21,52` | 1440 | `focus-walks.json` keys `*-1440` | OK as wrap; no change except ensure skip link target `main` receives focus |
| L7 | Footer is 11 px centered text with `·` separators, detached from the content width | `shell.tsx` footer | all | `index-empty-1440` | `text-xs` (12), left-aligned inside max-w container, separators as flex gap |

## Control room (index)

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L8 | Hero stat column: "3,560 candidates" is left-aligned while "3 vaults" is right-aligned and sits at a different baseline (y 468 vs y 456); big empty top 120 px of the dark panel | `routes/index.tsx` hero grid | 1440 | `index-compiled-1440` | Two equal stat blocks in a `grid-cols-2`, both left-aligned, aligned at the baseline with `items-end` |
| L9 | Atlas columns: vault cards, batch cards and the sealed-reserve card have equal outer heights, but the reserve card is mostly empty (dead space 77 px, measured `deadSpace 77` in 10 states) while batch cards carry 2 rows; reserve list sits mid-card | `components/atlas.tsx` | 1440 | `index-compiled-1440` | Top-align reserve content, use the same header row (eyebrow + title) as batch cards and the same 8 px row rhythm |
| L10 | Inspector (aside) is a different width from the reserve column and its top edge is 4 px above the vault row (y 566 vs 566 + 0) while the case-log card below is cut by the toast; gaps in the inspector are `[4, 2, 16, 20, 16]` px | `components/atlas-inspector.tsx` `aside.paper-sheet` | 1440 | `atlas-vault-selected-1440`, `index-compiled-1440` | Use `space-y-4` (16) uniformly; inspector sticky with same top as the vault row |
| L11 | Centre rows are 36 px buttons (below 40) with the count right-aligned in mono and the name in sans; numbers do not align with the batch total's right edge (offset 4 px) | atlas `button.min-h-9` | all | `index-compiled-1440` | `min-h-10`, shared right padding `px-3` for count and total |
| L12 | Primary actions "Investigate evidence" and "Show shared-paper baseline" are 36 px and have different visual weights (white fill vs outline) but identical size to secondary actions | `routes/index.tsx` | 1440 | `index-empty-1440` | Primary 40 px, secondary 40 px outline |
| L13 | At 768 the atlas stacks into one column with large gaps between vault cards and batch cards; connector lines between vault and batch disappear | `atlas.tsx` | 768 | `index-compiled-768` | 2-column grid at md, keep connector via border-left |

## Network

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L14 | Right column (Summary, Import) is 450 px shorter than the left: dead space below (measured `aside.space-y-6` dead space 450 empty, 250 with data) | `routes/network.tsx` | 1440 | `network-empty-1440`, `network-sample-csv-1440` | Make the aside `sticky top-4` or move Summary above the tables in a stat strip |
| L15 | Centre ID input is truncated to "prk-ipol", "sgr-sha" because the row grid gives it ~60 px while the name gets 80 px; trash button and number input share different heights (36/32) | `network-editor.tsx:243` ul `grid-cols` | 1440 | `network-sample-csv-1440` | Row grid `grid-cols-[7rem_1fr_6rem_2.5rem]`; all inputs 40 px |
| L16 | Table cell inputs are 32 px with inconsistent border styles: first-column inputs look borderless (bottom-border only), kind and vault selects are bordered | `network-editor.tsx:150-230` | 1440 | `network-sample-csv-1440` | Same input style in every cell, 40 px |
| L17 | Table header (ID, Name, Kind, Region, Batches held) is left-aligned but "Total" and numbers are right-aligned; "Batches held" values (1) left-aligned under a left header while their neighbours right-align | same | 1440 | `network-empty-1440` | Numeric columns right-aligned with `tabular-nums` including headers |
| L18 | Invalid CSV: horizontal overflow +458 px at 1440 (+106 at 768) from the unwrapped error line | `network-editor.tsx` import result block | 1440 / 768 | `network-invalid-csv-1440`, `network-invalid-csv-768` | `min-w-0 break-words` on the result list; `overflow-wrap:anywhere` |
| L19 | The reserve row has lock icon, `RESERVE` stamp and trash all on different baselines (stamp 6 px lower) | `network-editor.tsx` reserve row | 1440 | `network-empty-1440` | `inline-flex items-center gap-2` container |
| L20 | "Unsaved" stamp and Save button sit at different vertical centres in the page header | `routes/network.tsx` | 1440 | `network-sample-csv-1440` | `items-center` on the title row |

## Studio

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L21 | Three-column studio: the right column (evidence) is entirely empty until something is chosen: 1044 px of dead space, and the centre column ends 800 px above the left | `routes/studio.tsx`, `studio-evidence.tsx` | 1440 | `studio-empty-1440`, `studio-mapping-1440` | Two-column layout until evidence exists; empty state card with icon and one line |
| L22 | Left column cards: Curriculum sources, Source grounding and Family library have different header styles (title only, title + button below, title + icon) and padding (`p-5` vs `px-5 py-4`) | `studio-left.tsx` | 1440 | `studio-mapping-1440` | One `CardHeader` pattern, `p-5` everywhere |
| L23 | File name chip, attribution input and Import button are three separate 32 px stacked rows each of different widths; the attribution value is truncated ("…AntiBocor demo" cut), a second icon-only box appears beside the file chip | `studio-left.tsx:59` | 1440 | `studio-sample-filled-1440` | One form grid: file row, attribution row (full width), actions row; all 40 px |
| L24 | Curriculum source select shows "Synthetic mathematics curr" truncated (clientW 174 vs scrollW 282) next to a wider "Numeric" select; two selects in one row with unequal widths | `routes/studio.tsx` draft form | 1440 | `studio-sample-filled-1440` | Full-width stacked selects or `grid-cols-2` with `min-w-0` and tooltips |
| L25 | Source mapping rows: checkbox (13 px) aligned to the top of 104-116 px tall rows, text 12 px preview in gray, warning text red at 12 px | `source-mapping.tsx:33` | 1440 | `studio-mapping-1440` | 40 px row targets with the whole row clickable, preview `line-clamp-2` |
| L26 | Four objective cards at top have identical content sizes but the active card uses a 3 px top border, others 1 px, shifting text 2 px | `routes/studio.tsx` objective cards | 1440 | `studio-empty-1440` | Constant 2 px border, colour only changes |
| L27 | Family library rows: kind label (mono) and stamp are right-aligned above the stem, so each row has a floating right-aligned header over left-aligned text | `studio-left.tsx` | 1440 | `studio-mapping-1440` | Stamp and kind on the left of the row, or inline after the stem |
| L28 | Filter row: search 224 px, All kinds 102 px wrapped over All statuses on a second row with the usable count after it | `studio-left.tsx` | 1440 | `studio-mapping-1440` | One row: search flex-1 + two 40 px selects; count on its own line |

## Compile

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L29 | Left rail inventory plan table: columns Marks/Need/Usable/Missing are 20 px wide with `Need ≥` header overlapping neighbours and the "Author 2" button (96 px) squeezing the Missing digit ("2" clipped at the button edge) | `inventory-plan.tsx` | 1440 | `compile-compiled-1440` | Convert to a stack of objective cards with a 4-cell stat row, or widen the rail to 24rem |
| L30 | Number inputs "Shared families / Shared questions / Reserves" in one row: labels wrap to different line counts so the second input sits 8 px lower than the others | `inventory-plan.tsx:68` | 1440 | `compile-compiled-1440` | Labels with fixed min height or `grid-rows-subgrid`; align `items-end` |
| L31 | Buttons "Compare this policy", "Run solver check", "Edit blueprint" are full-width 36 px, between them are empty bordered cards (an empty card above "Edit blueprint") | `compile.tsx` left rail | 1440 | `compile-compiled-1440` | Remove the empty rule/card; 40 px buttons |
| L32 | Policy fields (blueprint form): first two inputs 40 px full width, third 36; checkbox label 12 px beneath | `compile.tsx:93-96` | 1440 | `compile-compiled-1440` | One input height |
| L33 | Overlap matrix: PER/SEL/SAB/R1/R2 cells 28 px squares with 0 and numerals at 10 px; header row letter-spaced | `compile.tsx` matrix | 1440 | `compile-compiled-1440` | 32 px cells, 12 px numerals, row headers left aligned |
| L34 | Paper table: seven columns, right-aligned numerics but first column header "Paper" 14 px and cells 11 px mono subtitle; compare checkbox column 20 px with no header icon | `print-room.tsx:69` | 1440 | `compile-compiled-1440` | Consistent 12 px mono for secondary lines, checkbox 40 px target |
| L35 | Paper card header: code left, marks right with "11 / marks" stacked; buttons "Paper PDF", "Marking scheme", "Validation" are one outline button and two borderless links, so three equivalent actions look unequal | `print-room.tsx:95-103` | 1440 | `compile-compiled-1440` | Three ghost/outline buttons of the same size |
| L36 | Tabs "4 questions / PDF": inactive tab contrast 4.1:1 (needs 4.5) | `ui/tabs.tsx`, `print-room.tsx:103` | all | `compile-compiled-1440`, `compile-pdf-tab-1440` | Use `text-ink-soft` (#53645e) instead of the 116,127,123 grey |
| L37 | Explore exposure panel: select 400 px wide, five 12 px checkboxes stacked, disabled "Calculate impact" 36 px, then a separate "Compare single-site exposure", then "Compare paper policies" heading with one button: dead right half | `resilience-lab.tsx`, `policy-comparison.tsx` | 1440 | `compile-compiled-1440` | Two-column grid: select + checklist left, results right; one action row |
| L38 | Structural fairness table: 5 paper columns of unequal width with chips wrapping to 2 lines ("2 ops · 3 values · 1-digit" breaks) and the red flag lines under it use `·` separators | `compile.tsx` fairness table | 1440 | `compile-compiled-1440` | Equal `grid-cols-[12rem_repeat(5,1fr)]`, one chip per line |
| L39 | Empty compile state: a 1105 px tall right panel with only a few lines of text (dead space 1005) | `compile.tsx` | 1440 | `compile-empty-1440` | Collapse height; show blueprint summary + single primary action |

## Forensics

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L40 | Three columns of very unequal height: left 1070 px ends at y 1390, middle 800, right 1850; the "What exactly was compromised?" decision panel starts at x 416 so it is not aligned with the left column edge | `routes/forensics.tsx` grid | 1440 | `forensics-photo-result-1440` | Make decision a full-width row below the grid (`col-span-full`); or sticky left rail |
| L41 | Evidence viewer image sits in a 420 px tall frame with 180 px of blank above and below the cropped photo (letterboxed) | `evidence-viewer.tsx` | 1440 | `forensics-photo-result-1440` | Fit the container to image aspect ratio or crop to content |
| L42 | Forensic run list: step names and durations right aligned but "0.0 s" wraps in "Match wording…" row to two lines | `steps.tsx` | 1440 | `forensics-photo-result-1440` | `whitespace-nowrap tabular-nums w-14` for duration |
| L43 | Datetime inputs: US placeholder format, 36 px, labels with "·" | `forensics.tsx:91-95` | 1440 | `forensics-empty-1440` | See symbols A9; 40 px |
| L44 | Lead cards: three candidates with differently coloured badges (Wording, Numbers, Semantic) where unselected ones fade to grey so scores are hard to compare | `forensics.tsx` candidates | 1440 | `forensics-photo-result-1440` | Constant badge style; selected state via border only |
| L45 | Scope option cards (4 buttons) have titles that wrap on 1-2 lines so sub-lines start at different y (e.g. "The whole paper for this batch" wraps) | `forensics.tsx` decision | 1440 | `forensics-photo-result-1440` | `min-h` on title or `grid-rows-subgrid` |
| L46 | Run analysis / Show original / Open original / Correct extraction buttons: mix of 36 px solid, borderless link-style, and outline at different heights | `evidence-viewer.tsx` | 1440 | `forensics-photo-result-1440` | One button row, 40 px |
| L47 | Checkbox "This paper has already been sat" floats top-right of the decision panel opposite the heading | `forensics.tsx:270` | 1440 | `forensics-photo-result-1440` | Move into the panel body as a form row |

## Recovery

| # | Issue | Where | Viewport | Screenshot | Fix |
|---|---|---|---|---|---|
| L48 | Horizontal overflow +123 px at 768 from the five-column incident timeline (`ol.grid li.relative`) | `recovery-timeline.tsx` | 768 | `recovery-activated-768` | `grid-cols-2 md:grid-cols-5` or vertical timeline under lg |
| L49 | Stamps row ("SELANGOR VAULT 02", "SUBMITTED BEFORE THE SITTING", "Paper not yet sat · first seen unknown") sit on one line with 2 rotated stamps at different tilt/baselines | `recovery.tsx` | 1440 | `recovery-activated-1440` | Straight `inline-flex items-center gap-2` row |
| L50 | Atlas copy on the left (4 cards) and "Who depends…" panel on the right start 36 px apart vertically and the right panel is 6 px taller than the atlas, ending ragged | `recovery.tsx` grid | 1440 | `recovery-activated-1440` | `items-stretch` grid, same top |
| L51 | Reserve card "Selangor" has a "RESERVE ACTIVE" stamp overlapping the batch name | `atlas.tsx` | 1440 | `recovery-activated-1440` | Stamp in its own row under the title |
| L52 | Exposure across incidents card: header columns (Scope, Status, Families, Candidates) at 11 px; Status and Families are not aligned with their data; 7 lines of unrelated rows (Confirmed exposed families, Same structure, Compromised reserves, Reserves already allocated) in two columns of unequal width | `cumulative-exposure.tsx` | 1440 | `recovery-activated-1440` | One `dl` with equal 2-col grid |
| L53 | "Revised active assignment": one card 660 px wide in a 1370 px container, leaving 50% blank on the right | `recovery-return.tsx` | 1440 | `recovery-activated-1440` | `grid-cols-[repeat(auto-fill,minmax(20rem,1fr))]` |
| L54 | Resolved banner uses a larger left padding than other cards; its CTA is 36 px outline | `recovery-return.tsx` | 1440 | `recovery-activated-1440` | Same `p-5` |
| L55 | Details summary "Dependency graph from the manifest" 14 px bold with default marker; card has different radius (`rounded-lg`) from the square `paper-sheet` cards used elsewhere | `recovery.tsx:96` | 1440 | `recovery-activated-1440` | Use `paper-sheet`, chevron summary |
| L56 | Uncertain related exposure: header columns Reason/Item/Papers/Candidates at 11 px with a 4-column grid whose widths differ from the table above | `recovery.tsx` | 1440 | `recovery-activated-1440` | Shared column template |
| L57 | Toast overlaps footer text at bottom right | `ui/sonner.tsx` | 1440 | `recovery-activated-toast-1440` | Offset 16 px above footer or top-right |

## Cross-cutting

| # | Issue | Where | Fix |
|---|---|---|---|
| L58 | Three heading systems: serif 40 px page title with a leading icon (Studio, Recovery, Forensics) and none on Control room and Network; `PageTitle` icon is 16 px, leaving title text 8 px off the left margin | `components/page.tsx` | Same title anatomy on every page; reserve an icon slot |
| L59 | Mono uppercase eyebrow labels at 10-11 px with 0.18em tracking used for card titles and data labels alike; hierarchy between eyebrow, serif card title and body is weak (eyebrow often sits above a serif title of 18 px) | all cards | One eyebrow style at 12 px, tracking 0.12em, only for section kicker |
| L60 | Control heights: 32 / 36 / 40 / 44 / 46 / 48 / 60 / 64 across buttons; inputs 30 / 32 / 36 | `ui/button.tsx`, `ui/input.tsx`, `ui/select.tsx` | Define sm 32 (dense tables only), md 40 (default), lg 48 (hero); drop others |
| L61 | Tap targets below 40 px, per page at 1440 (counts of distinct controls under 40 px high): header 7, atlas centres 6, Compile 9+, Network 30+, Studio 14, Forensics 8, Recovery 8; 0 under 24 px except the visually hidden skip link | all | Raise to 40 px (tables to 40 via row padding) |
| L62 | Tiny text: 11 px x232 nodes, 10.5 x29, 10 x18, 9.5 x15 | `style.css` utilities `text-[11px]`, `text-[10px]` | Floor body-support text at 12 px |
| L63 | Off-grid spacing: `gap-1.5` (6), `p-2.5` (10), `py-0.5` (2), `mt-3` mixed with `mt-4`; vertical rhythm between cards alternates `space-y-4` and `space-y-6` | all | `gap-2/4/6` only (8/16/24), `space-y-6` between sections, `space-y-4` inside |
| L64 | Card padding: `p-4`, `p-5`, `p-6`, `px-5 py-4` coexist | cards | `p-5` default, `p-4` for dense |
| L65 | Focus ring: global `:focus-visible { outline: 2px solid var(--ring); outline-offset: 2px }` works on controls, but the Tab walk found no ring on: Studio section containers (3 `div` stops with `tabindex`), atlas "Sealed reserves" buttons (4 stops), `input[type=file]`/checkbox hidden inputs on Forensics and Recovery (2 stops each; the visible label shows no ring) | `routes/studio.tsx`, `atlas.tsx`, `forensics.tsx` | Remove `tabindex` from non-interactive divs; style `label:has(input:focus-visible)` |
| L66 | Focus order jumps back: on index, Tab goes Perak vault, then back up to Selangor vault 02 and Sabah vault 03 (three `jumpedBack` events on atlas) because DOM order is column-major; Forensics "Add evidence" precedes the evidence it adds to | `atlas.tsx`, `forensics.tsx` | Reorder DOM to match visual order |
| L67 | Accessible names: all 7 routes pass (0 unnamed buttons, 0 unlabelled fields) | n/a | none |
| L68 | Heading hierarchy: one `h1` per page, no skipped levels found | n/a | none |

## Responsive (768)

768 px behaves as a tablet: header 193 px tall, atlas single column, left rails stack above content, three states overflow horizontally (L18, L48, `compile-reserve-paper-768`). No page defines an `md` grid for Compile, Forensics or Studio, so they jump from 1-column to 3-column at `lg`. Proposed: add `md:grid-cols-2` layouts and hide secondary rails behind tabs (`split-pane.tsx` already provides this pattern).

## Counts

68 items (L1-L68): header and navigation 7, control room 6, network 7, studio 8, compile 11, forensics 8, recovery 10, cross-cutting 11. Measured defects: 5 states with horizontal overflow, 1 contrast failure (4.1:1), 13 distinct control heights, 4 sub-12 px text sizes, 3 focus-order jumps, 6 stops without a visible focus ring.
