# Layout report
Verified with production builds (`vite build` + `vite preview`) through `./manage.sh e2e` on ports 29300/29373, 29310/29383 and 29320/29393 against throwaway databases `antibocor_e2e_<port>` (never the dev database). The sweep covered 11 states (control room empty and compiled, network, studio empty and compiled, compile empty and compiled, forensics empty and with a result, recovery empty and confirmed) at 1280x720, 1440x900, 1920x1080 and 768x1024, 44 captures in total. Screenshots are in `screenshots/after-layout/` and DOM measurements in `measurements/layout-after.json`. The audit spec is kept as `measurements/layout-audit.spec.ts.txt`.
Final measurement: all 44 states show 0 px horizontal overflow, 0 visible controls under 40 px tall and 0 text nodes under 12 px. Before the fix there were 5 overflowing states, 13 control heights and 4 sub-12 px sizes.
## Shared tokens and controls
- L60/L61 control heights: Button `default`/`sm`/`icon`/`icon-sm` are all 40 px, `lg` is 48 and `icon-lg` 48. The `xs`/`icon-xs` sizes were deleted along with their one caller (network centre rows). Input, NativeSelect and Select triggers (both sizes) are 40 px. Tabs lists are 48 px, so each trigger is about 41 px.
- L36 contrast: the inactive tab used `text-foreground/60` (4.1:1). It now uses `text-ink-soft` (#53645e, which passes AA).
- L62 tiny text: every `text-[9px]`, `text-[9.5px]`, `text-[10px]`, `text-[10.5px]` and `text-[11px]` became `text-xs` (12 px), and `text-[13px]` became `text-sm`. The `.eyebrow` and `.stamp` classes are 12 px. Placeholder `<mark>` chips are 12 px.
- L59 eyebrow tracking 0.18em -> 0.12em; stamp tracking 0.2em -> 0.12em.
- L49 stamps: the -1.5 deg rotation was removed, so stamps sit on the same baseline as neighbouring text and controls.
- L63 off-grid spacing: `gap-1.5`, `py-1.5`, `px-1.5`, `py-2.5`, `px-2.5`, `p-2.5`, `py-0.5` and `grid gap-1` were snapped to the 4/8 px scale. `min-h-8`/`min-h-9`/`h-8`/`h-9` became 40 px. The overlap matrix cells went from 28 to 32 px (L33).
- Raw `<input>` fields (forensics and additional-evidence datetimes, resit code and times, recovery lead times) now use the shared `Input`, so they share its height, border, focus ring and padding (L32, L43).
## Header and navigation
- L1: the header is a grid with brand, context and controls on one row at lg and above. Below lg, context drops to a full-width second row and the language and reset controls stay top-right and wrap instead of overflowing. At 390 px this fixed an 85 px overflow found by `shell.spec`.
- L2: the header controls are 40 px. The EN/BM group has 4 px of inner padding.
- L3/L4: every stage link is a fixed 56 px row with `items-center`. The status sub-label sits inline after the label (shown from xl) instead of on a second line, so all labels share one baseline. The gaps between items are uniform.
- L5: an `aria-hidden` divider separates the pages (Control room, Network) from the numbered workflow (1-4). The chevrons appear only from lg.
- L7: the footer is left-aligned inside the 1600 px content container, uses 12 px text and separates items with `Meta` dividers and a flex gap.
## Control room
- L8: the hero stats (population and vaults) use the same 48 px numeral, are both left-aligned and are bottom-aligned in one flex row that wraps on narrow widths, where the numbers used to collide.
- L9: the sealed-reserve card content is top-aligned with the same header rhythm as the batch cards. Only the header is a button. The reserve list is plain content with 8 px row spacing.
- L10: the inspector column uses `space-y-6`, the same as the atlas grid gap. The "Edit network" link is a 40 px target.
- L11: centre rows are 40 px.
- L13: the atlas uses 2 columns from sm and 4 from lg (it used to drop to 1 column at 768).
## Network
- L14: the summary and import aside is sticky at xl, so it no longer leaves 450 px of dead space beside the tables.
- L15/L16: centre rows use a `7rem / 1fr / 6rem / 2.5rem` grid inside a wider Centres column, so IDs are no longer truncated. All cell inputs and remove buttons are 40 px.
- L17: the "Batches held" header and values are right-aligned like the other numeric columns.
- L18: CSV error rows wrap with `overflow-wrap:anywhere` in a `min-w-0` list, which removes the +458 px overflow.
- L19: the reserve row's stamp and count share one `flex items-center justify-end` line.
- Alert boxes use `p-5`, the same as cards (L64).
## Studio
- L21: until a draft exists, Studio shows two columns (sources and authoring desk). The evidence column appears only once there is a draft or draft history, which removes the empty right column.
- L22/L23: the source import form is a grid with the file and sample row, a full-width attribution field and the import action, all 40 px. The file label shows a focus ring when its hidden input is focused (L65).
- L27/L28: in the family library, the kind and stamp sit at the left of each row above the stem. The filter row is a flexible search field plus two 40 px selects.
- The draft actions (Draft, Cancel) are one 48 px button row with a gap, replacing the margin hacks.
## Compile
- L29: the left rail is 384 px wide. The "Author N" action moved under the objective name, so the Marks, Need, Usable and Missing columns have room and padding. The table scrolls inside its card if needed.
- L30: the policy-variant inputs bottom-align (`items-end`), so inputs line up even when labels wrap.
- L31: the blueprint card no longer draws an empty top rule above "Edit blueprint". Rail cards are spaced 24 px apart.
- L32: the structural-balance checkbox label is 14 px with a 40 px row.
- L34: the compare checkbox sits in a 40 px label target. Paper name buttons are 40 px.
- L35: Paper PDF, Marking scheme and Validation are three equal outline buttons.
- L37: Explore exposure is one column (max 36 rem) until a result exists, then switches to two columns. Checkbox rows are 40 px.
- The page sections use one 24 px rhythm (`space-y-6`) instead of mixed `mt-6`/`mb-5`. The mode toggle buttons are at least 40 px.
## Forensics
- L41: the evidence viewer frame fits the image (min 160 px, max 420 px) instead of a fixed 420 px letterbox.
- L42: step durations are `whitespace-nowrap tabular-nums`, so "0.0 s" no longer wraps.
- L44/L46: "Open original" is an outline button like its neighbours. Evidence tabs and report rows are 40 px. Finding titles are 40 px targets.
- L45: scope option cards are flex columns, with the candidate count pushed to the bottom, so the counts align across cards even when titles wrap.
- L47: the "already sat" checkbox is a 40 px form row under the heading, using the standard checkbox colour.
- Column gaps are 24 px.
## Recovery
- L48: the incident timeline is a 2-column grid below lg and a column-flow row from lg. The timeline overflowed at 768 before this change.
- L49: the stamp row sits straight on one baseline (rotation removed).
- L53: option cards use `items-start` and three columns from xl.
- L55: the dependency-graph disclosure uses `paper-sheet p-5` with a 40 px summary row.
- Compare recovery options: the sample icon and Compare button are aligned with the inputs rather than with their helper text.
## Not changed
- L6, L67, L68: no defect (accessible names and heading levels pass).
- L39/L40/L50/L52/L56/L57: the grids are content-driven and now share the 24 px rhythm. Making the forensics decision span full width or restructuring the exposure tables would be a redesign, not a balance fix. The toast position is left to Sonner's default.
## Checks run
- `./manage.sh check`: typecheck and build pass.
- `./manage.sh test`: 497 API tests and 1026 web unit tests pass.
- `./manage.sh e2e --grep-invert "layout audit"`: 36 passed and 1 failed (`shell.spec` 390 px overflow from the header). After the header fix, `./manage.sh e2e shell.spec` passed 5 of 5.
## Review round 2
- L66 focus order (no change): each atlas column is a vault followed by its batch, so DOM order reads column by column. Focus follows the same unit order as the visual grouping.
- L65 focus-visible: the visually hidden file inputs on Forensics, the additional-evidence form and Studio sources now show the ring on their label through one global `label:has(input.sr-only:focus-visible)` rule. The per-component Studio variant was removed. Atlas sealed-reserve buttons were already removed in round 1, and checkboxes take the global `:focus-visible` outline.
- L58 page title anatomy: `PageTitle` now requires an icon. Control room uses the vault icon, Network the distribution icon, the local AI page the code icon, so every title starts at the same x offset.
- L25 source mapping: rows are 40 px minimum, the whole row is the click target, excerpts are `line-clamp-2`, and the checkbox is centred with a 12 px gap.
- L38 fairness table: `table-fixed` with a 12 rem label column gives the five paper columns equal width.
- L12, L20, L24, L26: verified fixed in round 1 (both actions 40 px, title row `items-center`, selects `min-w-0` truncating in two equal columns, objective cards a constant 2 px top border).
- New: the Network CSV preview counts wrapped and clipped "Candidates" in the narrow 4-column rail. They are now a 2x2 grid.
- Coverage: the sweep now includes `network-invalid-csv` and `compile-reserve-paper` (52 states at 4 viewports). 0 small targets, 0 tiny text, no page overflow. The only flagged items at 768 are wide tables inside their own horizontal scroll container.
## Checks run (round 2)
`./manage.sh check` passes. `./manage.sh test`: 497 API and 1026 web tests pass. `./manage.sh e2e`: 37 passed.
