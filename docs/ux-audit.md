# UX audit

## Method

- Code: before the visual changes.
- Serving: the production build (`pnpm build`), served by `vite preview` on port 4317 with `/api` proxied to the dev API on port 8000. The audit only reads that data. It navigates and never clicks.
- Script: `pnpm audit:routes --base <url> --out <dir>` (`apps/web/scripts/screenshots.mjs`). It visits `/`, `/studio`, `/compile`, `/forensics` and `/recovery`, waits for `networkidle` and an `h1`, and saves a full-page PNG per route and viewport plus `report.json`. The report holds console errors and warnings, page errors, failed requests (failed or status ≥ 400), horizontal overflow, and quick accessibility checks (h1 count, skipped heading levels, unnamed buttons and links, unlabelled fields, images without `alt`, first focus after one Tab).
- Viewports: 1440×900, 1280×720, 1920×1080, and 390×844 as a mobile device (touch, device scale factor 2). Overflow is measured against the requested width, because a mobile browser widens `innerWidth` to fit overflowing content.
- Scenario: the user's data at capture time. Original sitting `MATH-DEMO-2`, 5 isolated papers, 24 approved families, no evidence reports and no confirmed incident.
- Output: [`screenshots/before/`](screenshots/before/) (20 PNGs and `report.json`).

## Test baseline

Runs used the earlier visual baseline. Raw output is outside git in `/tmp/atlas-baseline/`.

| Check | Before the serving fix | After the serving fix |
|---|---|---|
| `./manage.sh test`: pytest | 162 passed in 167.48 s | not rerun (no backend change) |
| `./manage.sh test`: vitest | 86 passed (4 files) | 86 passed (4 files) |
| `./manage.sh check` | API import, typecheck and build passed | `pnpm typecheck` passed |
| Browser suite, run 1 | 10 passed (58.0 s): warm-up + 9 specs | 9 passed (45.6 s) |
| Browser suite, run 2 | 10 passed (57.6 s): warm-up + 9 specs | 9 passed (47.5 s) |

The browser suite has 9 tests: two in `a2ui.spec.ts`, two in `compile.spec.ts`, and one each in `full-loop`, `photo-inclusion`, `recovery`, `resit` and `studio`. Before the fix, the count of 10 included the `warmup` setup test. No test failed in any run.

The task brief's figures (137 backend and 84 frontend tests) predate the current code. Today's counts are 162 and 86.

## Vite diagnosis and fix

The intermittent `Failed to fetch dynamically imported module`, `504 (Outdated Optimize Dep)`, `new dependencies optimized … reloading` and `ERR_ABORTED` on `/node_modules/.vite/deps/*` errors did not reproduce on Vite 8.4.1. Four dev-server runs were made:

1. With the warm-up project: 10 passed.
2. With the warm-up project again: 10 passed.
3. With a cold cache and no warm-up (`--project e2e --no-deps`): 9 passed.
4. With a cold cache, no warm-up and no `optimizeDeps.include`: 9 passed.

The only browser messages the dev server forwarded were these:

```
[WebServer] 3:40:04 PM [vite] (client) [console.warn] Lit is in dev mode. Not recommended for production! See https://lit.dev/msg/dev-mode for more information.
[WebServer] 3:40:19 PM [vite] (client) [console.error] Agent execution failed: TypeError: network error
```

The Lit warning comes from the A2UI renderer's development build and appears on every Studio visit. The agent error appears once per run, in `full-loop.spec.ts`. The spec calls `page.goto('/compile')` while the Studio's AG-UI stream is still open, so the navigation aborts the request. Neither message comes from the dependency optimiser.

The error class belongs to the dev server. It compiles each route on demand and re-optimises dependencies it discovers at runtime. The warm-up project and the `optimizeDeps.include` list worked around both behaviours, and the brief asks for reliability checks on a production build. So the suite no longer uses the dev server. The third Playwright `webServer` now runs `vite build`, then `vite preview` with `API_PROXY_TARGET` (the preview inherits `server.proxy`). The changes are:

- `tests/warmup.setup.ts` and the `warmup` project are deleted.
- The `VITE_CACHE_DIR` override is removed from `vite.config.ts`, because nothing sets it any more.
- `optimizeDeps.include` stays, because `./manage.sh dev` still uses the dev server. The runs showed no new runtime-discovered dependency.

The preview serves SSR routes: `/studio` returned 200 and `/api/health` returned the API's health JSON through the proxy. After the change, both browser runs passed with no Vite import or network errors. The preview does not forward browser console messages, so the two dev-only lines above no longer appear in the log.

## Per-route findings

`report.json` records no console errors or warnings, no page errors and no failed requests on any route at any viewport. Every page has exactly one `h1`, no skipped heading levels, no unnamed buttons or links, no unlabelled fields and no images without `alt`. At every route and viewport, the first Tab focuses the AntiBocor logo link (`<a class="group flex items-center gap-3" href="/">`). There is no skip link.

These findings apply to every route:

- **Header at 1280–1920 px.** The four stage links, the status, the sitting and Reset fit on one row. The model status is a green dot plus "Local AI ready · qwen3:8b + bge-m3".
- **Header at 390 px.** The logo, the sitting and Reset take two rows. The stage nav scrolls sideways inside `overflow-x-auto`, so Detect and Recover sit off screen and the labels truncate ("24 approved fa…", "5 isolated pape…"). The model status is not shown.
- **Background.** In the full-page captures, the body's radial gradients with `background-attachment: fixed` end in a visible band at the first viewport's height (Studio and Forensics at 1440×900).

### Control room (`/`)

- At 1280, 1440 and 1920 px there is no overflow. Three vault-and-batch columns, the national reserve store and the Isolation summary fit on one row. The page shows 5 papers, 0 shared families and 3,560 candidates, plus "A leaked paper reaches at most 1,640 of 3,560 candidates."
- At 390 px there is no overflow. The cards stack in one column, about 3.8 screens tall at 1,927 CSS px, and the Isolation summary and the next actions come only after all three batches and the reserves.
- The reserve store and the sealed-reserve card use ochre with a guilloche pattern.

### Assessment studio (`/studio`)

- There is no overflow at any viewport.
- At 1440 px the curriculum-source select truncates its value ("Synthetic mathematics curriculu…").
- The draft panel uses guilloche. Template variables are marked in ochre (`bg-ochre-soft`).

### Compile papers (`/compile`)

- At 390 px, `scrollWidth` is 262 px wider than the viewport (652 CSS px against 390). The mobile browser zooms the whole page out to fit, which shrinks all text to roughly 60 %. The outermost offending elements are the constraints `aside.space-y-4` and the Perak paper `section`, both ending at 652 px. The structural fairness table (`table-fixed`) and the shared-families matrix force the width. In total, 284 elements extend past 390 px.
- At 1280–1920 px there is no overflow.
- Overlap matrix cells show their state by fill colour alone. Reserve stamps use ochre (`border-ochre text-ochre`).

### Forensics (`/forensics`)

- There is no overflow at any viewport.
- The empty state ("Submit evidence to begin.") is a 320 px guilloche sheet.
- The "First seen" default comes from the device clock (`Date.now()` adjusted by the time-zone offset).
- The disabled "Analyse evidence" button is a pale blue-grey fill.

### Recovery (`/recovery`)

- There is no overflow at any viewport.
- With no confirmed incident, the page is a single sheet with "No confirmed incident." and a "Go to forensics" button.

## Preserve

- The real AG-UI step timeline in Studio (`components/steps.tsx`), driven by streamed run events.
- The read-only A2UI review surface, which refuses unsupported components (`a2ui.spec.ts`).
- The overlap matrix between papers and the structural fairness table on Compile.
- Containment counts: "A leaked paper reaches at most N of M candidates" and the shared-paper baseline comparison.
- Uncertain related exposure kept separate from confirmed exposure and never counted ("+N candidates, not counted").
- The explicit reserve affirmation (a radio choice) before activation on Recovery.
- Shortage links from Recovery and Compile to Studio to author more families.
- Bilingual paper content (Malay prompt plus English gloss) and mono IDs, paper codes and hashes.
- One `h1` per page, labelled fields and named controls, which the audit found clean.

## Broken / to change

- **UX-02, UX-06:** colour-only status. The ModelStatus dot (`bg-verdigris`/`bg-oxblood`, `__root.tsx:52`) and the overlap matrix cells on Compile need text or icons.
- **UX-02:** ochre carries meanings other than "uncertain": sealed reserves (`network.tsx`, `compile.tsx:119`), the reserve radio accent, the "AI drafted · examiner approved" badge (`studio.tsx:138`), template variable marks and the photo region boxes.
- **UX-02:** the body has radial gradients with `background-attachment: fixed`, and `.guilloche` is used in `index.tsx`, `studio.tsx`, `compile.tsx`, `forensics.tsx` and `network.tsx`.
- **UX-02:** Reset uses `window.confirm` (`__root.tsx:96`). It needs a dialog and a clear secondary label.
- **UX-11:** there is no skip link (the first Tab lands on the logo) and no focus management after navigation or actions.
- **UX-02:** at 390 px the stage nav hides Detect and Recover behind sideways scrolling, and the model status disappears.
- **UX-06:** at 390 px Compile overflows by 262 px. The fairness table and the overlap matrix need their own scroll regions.
- **UX-03:** the Control Room computes reach from the original compilation, not from the active deployments.
- **UX-02, UX-03:** "original sits in N days" is computed from the device clock (`__root.tsx:63`).
- **UX-07:** the Forensics "First seen" default also comes from the device clock (`forensics.tsx:31`).
- **UX-03:** on mobile, the Control Room shows the Isolation summary and next actions after every batch.
- **REC-01** (owned by the backend workflow): Recovery applies plans with a hard-coded `printing_feasible: true` (`recovery.tsx:220`).
- **UX-05:** the Studio curriculum-source select truncates its value at desktop widths.

## After the shell

Captured with the same method on the earlier shell implementation and the same read-only dev data: original sitting `MATH-DEMO-2`, 5 isolated papers, 24 approved families, no evidence reports. Output: [`screenshots/after-shell/`](screenshots/after-shell/) (20 PNGs and `report.json`).

### Overflow and console, before and after

Each cell shows overflow (`scrollWidth` minus the requested width, in CSS px) and then console entries (errors, warnings and page errors), before → after.

| Route | 1440×900 | 1280×720 | 1920×1080 | 390×844 |
|---|---|---|---|---|
| Control room | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 |
| Assessment studio | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 |
| Compile papers | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | **262 → 0 px** · 0 → 0 |
| Forensics | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 |
| Recovery | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 | 0 → 0 px · 0 → 0 |

No request failed in either capture. Compile's overflow came from grids with an implicit `auto` column, which let the overlap matrix and the paper sheets set the minimum width. An explicit `minmax(0, 1fr)` column fixes it, and the fairness table now scrolls inside its own container.

### Tests

| Check | Result |
|---|---|
| `./manage.sh check` | API import, typecheck and build passed |
| `pnpm test` (vitest) | 251 passed in 6 files: 86 existing, 19 token contrast, 146 dictionary parity |
| Browser suite (`E2E_API_PORT=18310 E2E_WEB_PORT=15310`, production preview) | 14 passed in 1.1 min: the 9 existing tests and 5 in `shell.spec.ts` |

### Accessibility fixes

- The first Tab now focuses "Skip to content" on every route and viewport, and Enter moves focus to `#main`.
- After a route change, focus moves to `#main` without scrolling, so keyboard and screen-reader users start at the new page.
- The active stage link has `aria-current="page"` and an ink underline, so the active state does not rely on colour. The wordmark links home without reporting itself as the current page, so the header announces the current page once.
- Local AI readiness is a stamp with an icon and text ("Local AI ready" or "Local AI unavailable"). Each model's status is in screen-reader text instead of a `title` tooltip.
- Reset opens a dialog with a title and a description of what is deleted. Focus starts on Cancel, and Escape closes it and returns focus to the trigger.
- The EN/BM switch is a labelled group of `aria-pressed` buttons with `lang` attributes, and `<html lang>` follows the choice.
- At 390 px all five stage links fit on one row with no sideways scrolling. Their status lines appear from 1024 px.
- The sitting shows its start in Malaysia time (MYT) instead of a day count from the device clock.
- Under `prefers-reduced-motion: reduce`, animations and transitions last 0.01 ms and start without delay, so staggered entrances appear together.
- At 390 px, Studio shows Draft and Inventory as tabs instead of one long column. Both layouts share one tree, so crossing 1024 px keeps unsaved draft edits.
- The uncertain colour now marks uncertain exposure only. The Compile reserve stamp, the Studio "AI drafted" badge and the template-variable marks use neutral tones.

### Known limitations

- In BM, only the shell, the shared components and the five page titles are translated. Route bodies stay English until the per-screen tasks. `<html lang="ms">` still covers those English bodies, so a screen reader reads them with Malay pronunciation until each screen is translated.
- **UX-07:** Recovery still uses the uncertain colour for the selected reserve and its radio accent.
- **UX-08:** Forensics still uses the uncertain colour for the photo region boxes and the fusion lead.
- The per-screen redesigns (UX-03 to UX-08) are still pending, so findings such as the Control Room reach from the original compilation and the Forensics "First seen" device-clock default remain.
- The scenario selector is a slot (`scenarioSlot`) that waits for the scenario API. Today it shows a read-only "Synthetic scenario" stamp and the candidate total.
- The sitting selector is read-only and shows the original compilation's sitting.

### Unsaved evidence corrections

While an OCR correction has unsaved changes, the application blocks in-app navigation, incident switching, new evidence or analysis, scenario changes and reset. Refreshing or closing the tab still uses the browser's unload warning. Save or discard the correction to continue. A separate tab or external API client can still change the active scenario; this is a local interface safeguard, not a cross-client lock.

Verified with two production-build browser tests covering correction, navigation and incident switching, plus TypeScript and frontend unit checks. No first-time participant session was conducted for this change.
