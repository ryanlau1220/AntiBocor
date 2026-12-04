# Evaluation notes

Development measurements on synthetic fixtures, 4 December 2026, on the laptop described in [decisions](decisions.md). These reports are historical measurements from before the latest correctness changes; rerun the evaluations before using the figures to describe the current build. They are not accuracy estimates for real papers, photographs or candidates.

## Automated tests

- Backend: `cd apps/api && uv run pytest -q` — 137 tests in 134 s (load average 1–6), against a PostgreSQL database created for the session and dropped after it, covering the expression whitelist, exact evaluation, operation counts and rendering, all 24 fixture families (every sampled instance solved independently by SymPy, and no question giving away its answer), the generation acceptance and mutation tests below, the question-kind schema, isolated compilation with zero shared families or questions and one multiple-choice question on every paper, the exposure-weighted objective, the shared-paper baseline, structured shortages, replay, including a search stopped by its deterministic limit, the structural fairness report and its flags, which name only the outlying papers, sibling detection, answers and keys only in marking schemes (checked by extracting PDF text), bundled fonts, question blocks across page breaks, real RapidOCR and QR decoding of a rendered paper photographed as JPEG, derived copies (perspective, code rotation, deskew, recorded passes, recomputation from the original), the synthetic evidence kinds, evidence fusion (instance, family and paper leads, other leads, contradictions and abstentions), uncertain related exposures for every reason, inclusion and the paper scope, impact for every scope, reserve independence, replacement and shortage, the Studio gates with their evidence, the Pydantic AI authoring loop with three bounded attempts, schema and request failures (against a Pydantic AI `FunctionModel`), examiner revisions, previews without model calls and re-checked approval, hybrid retrieval (objective filter, scores, context budget, embedding cache), learning-standard PDF chunking and source summaries, the A2UI tree contract, the AG-UI event sequences, and the API flows: reserve activation, replacement → shortage → AI-drafted family → successful recompilation, post-sitting resit scope with stale-plan rejection, inclusion with rejection of plans made before it, the shared baseline's reach, manifest and replay, the per-paper validation report, including papers no longer in use, and the reset of the scenario. The persistence tests check that the migrated schema matches the models, that the SQL dependency trace equals the recovery impact in 92 comparisons across four states (isolated compile, an activated reserve, an applied replacement, the shared baseline), that stored papers and evidence are re-hashed on every read and fail when altered or missing, and that both vector caches embed each text once.
- Web unit tests: `cd apps/web && pnpm test` — 84 Vitest tests in 4 files in 0.5 s (load average 0.6), covering the API helper (GET, JSON and multipart POST, error details) and its labels for papers, scopes, questions, candidate counts and times; the A2UI tree validator (an accepted read-only tree and every rejection: message count, catalog, surface id, root, duplicate and missing children, detached components, components and properties outside the catalog, text length); AG-UI step handling (started, finished, failed and annotated steps, A2UI activity, run errors and results, ignored events); and the forensic scope options and labels (instance, family, batch, reserve-paper and storage-site options per lead, de-duplication across leads, the no-lead fallback, supporting evidence lines).
- Browser: `cd apps/web && pnpm exec playwright test` — 8 tests after a warm-up step that loads every page once, against a fake Ollama that cites the first source its prompt lists and a database recreated for the run's API port: shared-paper baseline → independent variants → replay, with multiple-choice options, the uncalibrated fairness table and a paper's validation dialog (4 of 4 questions validated, a JSON download, `passed` true from the API) on the Compile page; a recovery replacement in use, applied after a confirmed family leak, opening its own validation dialog from the Compile page (passed, 4 of 4, a download named after the replacement); the full loop: text source import → draft with the fake model through the real AG-UI run → edit → approve → compile → pasted-text evidence → family confirmation double-submitted (two 200 responses with one `confirmed_at`, a same-scope retry answered 200, a different-scope retry refused with 409, one confirmation decision) → replacement applied with the request duplicated at the network level (two 200 responses with one `applied_at`, the state version raised once, one deployment history entry) → an API retry that leaves the state version unchanged → the replacement paper's PDF; the full compile → cropped-photo forensics → storage-site confirmation → reserve activation flow; upside-down page photo → whole Sabah paper → inclusion of its structure twin on the Selangor paper, which adds Selangor's centres → replacement refused for lack of independent families, with a link to author one; acceptance and rejection of A2UI review surfaces; and draft → edit → failing edit → fix → approve in the Studio with exactly one model call. Three consecutive runs on ports 18150/15150, the first from a deleted Vite cache, each passed 9 of 9 (8 tests and the warm-up): 42.9 s at load average 3.1, 44.5 s at 4.6 and 44.0 s at 4.6, before the merge with PostgreSQL. After it, with each run recreating its database first, three more consecutive runs passed 9 of 9: 55.7 s at load average 3.4, 55.3 s at 3.4 and 56.9 s at 5.1. Earlier, under heavy load (load average 12–17), 4 full runs failed in `a2ui.spec.ts`, the first spec alphabetically: its first visit to `/studio` waited for a cold Vite dev server to compile the route, longer than the 5 s default assertion timeout. The warm-up project now loads `/`, `/compile`, `/forensics`, `/recovery` and `/studio` before any spec, and the config sets a 180 s test timeout and a 15 s assertion timeout.

## Browser investigation after the correctness changes

A full isolated browser run passed eight checks and timed out on the final Studio case after Vite logged a failed dynamic import. A separate Studio run passed the warm-up and test after correcting an outdated expected combination count, but its warm-up also logged a failed client-module import. In a separate diagnostic against an isolated API/database, 12 fresh-browser navigation sequences completed; one recorded Chromium `net::ERR_NETWORK_CHANGED` for `virtual:tanstack-start-dev-client-entry`. The exact cause of the intermittent Vite import failures is not established, and the diagnostic does not prove the failures have the same cause. No retries or application changes were added to hide the error. Re-run the full browser suite on the final build and investigate further if it recurs.

## Question generation

- Acceptance (`test_generation_acceptance_over_1000_instances`): every fixture family generates up to 60 instances with seed 42 and up to 60 with seed 7, giving 1,905 distinct instances. A reference check written in the test, without the validator's code, re-checks each one: both sides of the relation are equal under exact fractions, the answer equals the unknown's value and is positive, no `{` or `}` remains in either language, every shown value appears in the English prompt or the displayed math, a multiple-choice instance has 4 distinct options with the key on the answer and no other option satisfying the relation, and rebuilding from the sampled values gives the same instance, including its option order. 0 of the 1,905 accepted instances failed. Generating them takes 3.9 s at load average 21.
- Mutation (`test_independent_validator_rejects_mutants`, Hypothesis, 120 examples over all 24 families and up to 8 instances each): the validator must reject the answer ± δ (δ from 1 to 40); one relation value other than the unknown + δ; the first `+` in the relation flipped to `-` (8 families have one); a placeholder leaked into the stem; and, for multiple choice, the key moved to another label, a distractor copied over another, and the answer written into a distractor slot. The value and operator mutants are asserted only when exact substitution shows the relation broken. On the fixture that held for every sampled instance and every δ, so no mutant was skipped. Every mutant was rejected.
- Schema: an undeclared name in a distractor, 2 distractors, duplicate distractors (`c/a` and `c / a`), an unknown kind and a missing kind are all rejected.
- No question states its own answer (`test_no_question_states_its_own_answer`). For every fixture family, the test lists the shown values that state the quantity asked for under another condition, such as y at another x, the hours taken by another number of painters, or the price before a discount or tax. Seven families have one. None of the 779 instances those families can generate has an answer equal to it. Before this change, four variation families could ask about the very condition they gave ("y = 72 when x = 8 … find y when x = 8"): 440 of their 6,036 combinations, including two questions on the default reserves. Their given and asked conditions now come from disjoint ranges.
- Every combination of every fixture family is valid: 7,702 in total.

## Compiler

Three runs of each case on the current fixture, at load average 6–10, with two other workstreams on the same CPU. Solver and total times vary with the load. CP-SAT's deterministic time does not, and since the question kinds are balanced per paper it is also the limit that stops a search (10 units by default, with a 60 s wall-clock safety net).

- Default request (isolated, no sharing allowed): OPTIMAL with objective 0, in 0.43–0.44 s of solver time (0.96–1.14 s including instance generation and the fairness report), with a deterministic time of 0.16. Every paper carries exactly one multiple-choice question; before the balance the counts were 0, 1 and 2 on the primaries and 2 and 1 on the reserves.
- Shared-paper baseline (`mode: "shared"`): OPTIMAL with objective 0, in 0.21–0.22 s of solver time (0.68–0.77 s in total), with a deterministic time of 0.08. The three primaries are copies of one paper with distinct form IDs; the two reserves share nothing with it or with each other. The common paper and both reserves carry two multiple-choice questions each.
- Weighted scenario: with the first two families of each objective excluded (four left per objective, for five papers) and one shared family allowed per pair of papers, at least four pairs must share a family. CP-SAT returned OPTIMAL with objective 57,200 in 2.9–4.3 s of solver time (4.7 s in total): 11,440 candidate-weighted shares at the sharing scale of 5, and a kind spread of 0. It chose the four cheapest pairs: Perak–Sabah (1,160 + 760), Selangor–Sabah (1,640 + 760), Perak–Selangor (1,160 + 1,640) and Sabah–reserve (760 + 3,560), the same sharing cost as without the balance, and every paper carries one multiple-choice question. The other reserve shares nothing, and no question is shared. The optimality proof takes 9.2 units of deterministic time, against 2.5 without the balance, so the test for this scenario allows 30 units instead of the default 10.
- Work limit: stopped at 0.5 units, the weighted scenario returns FEASIBLE with the same objective, not yet proven, and two runs give identical papers. Eight papers (five reserves) with one shared family allowed, the hardest setting the Compile page accepts, never proves optimality: at the default 10 units it returns FEASIBLE with objective 152,001 (30,400 candidate-weighted shares and a kind spread of 1) after 9.4 s of solver time at load average 1. At 2 and 3 units, three runs each at load average 9 gave identical papers and objectives, while the solver took 5.7–10.1 s and 7.4–13.5 s. Under the former 10 s wall-clock limit, the same setting kept whatever incumbent the CPU had reached when the clock ran out.
- Replay: recompiling the default compilation from its stored request reproduced all 5 papers question for question in every run.

## Fairness and validation reports

- Structural fairness of the default compile (5 papers, tolerances of 1): 13 advisory flags, none on marks, which match on every paper (3 + 3 + 3 + 2 = 11). By check: kind 4, operations 4, shown values 3, answer magnitude 2, cognitive level 0 (every fixture family is `application`). Every objective mixes written and multiple-choice questions across papers, by design of the fixture: each kind flag names the papers whose question in that objective is multiple choice. A numeric flag names only the papers on the smaller side of the spread. In *Linear equations*, the operations flag names Perak alone (`a*x + b = c*x + d`, 4 operations against 2 on every other paper), and in *Consumer mathematics* the answer-magnitude flag names reserve 2 alone (4 digits against 2 or 3). One flag names four papers, because the *Speed, distance and time* operation counts tie at both ends (1, 3, 1, 3 and 2). 15 of the 20 objective cells carry a marked feature; before, every paper at either end was named, and all 20 cells were tinted. The shared baseline's three copies give 0 flags among themselves; with the reserves they give kind 4, operations 4 and shown values 2. The weighted scenario gives kind 4, operations 3, shown values 3 and answer magnitude 1. The flags are review prompts: the papers are uncalibrated, and nothing here claims equal difficulty.
- `test_imbalance_is_flagged`: two one-question papers in one objective, with 1 versus 4 operations, a 1-digit versus a 3-digit answer, and one written and one multiple-choice question, give exactly the operations and answer-magnitude flags (both papers, a tie) and the kind flag (the second paper). `test_numeric_flags_name_only_the_outlying_papers`: five one-question papers with 2, 4, 2, 2 and 2 operations give one operations flag, naming only the second paper.
- Validation report (`GET /api/forms/{id}/validation-report`) for the default Perak paper: passed, blueprint satisfied, 4 of 4 instances re-validated by the independent SymPy validator, 4 overlap rows (the other primaries and both reserves) with 0 shared families and 0 shared questions against caps of 0, both stored PDFs re-hashed and intact, and the 4 flags that name it. On the shared baseline the two other copies are marked `same_paper` with 4 shared questions each, and the report still passes. An unknown form returns 404.
- Papers no longer in use: in the demo flow, the replacement for a Selangor family leak (its linear question) reuses 2 families and 2 questions of the superseded Selangor paper, its variation and consumer-mathematics questions, because the confirmed scope excluded only the leaked family. The one linear family still free is multiple choice, so the compiler replaced the superseded paper's multiple-choice motion question with a written one, keeping one multiple-choice question on every paper in use. The two papers are never in use together, so the superseded paper's report compares it only with the 4 other papers of its compilation, and it passes; when it was compared with the papers in use, it failed on the questions its replacement reuses. The Perak paper, still in use, gains a row for the replacement, with nothing shared. A paper from an earlier compilation is likewise compared only within its compilation, so compiling the same request again, which selects the same questions, does not fail the earlier papers.
- Visual check of the Compile page at 1440 px: the fairness table sits under the papers, no cell is tinted, each flagged feature (operations, values shown, answer digits or the MCQ chip) is marked in its cell, and the flag list is in two columns. After a replacement is applied, a *Replacements in use* row under the papers shows the Selangor replacement with its PDFs and its own validation dialog: passed, 4 of 4 questions validated, 0 shared with the Perak and Sabah papers and both reserves, and its 2 flags. The validation dialog shows the overlap table, per-question structure, both hashes and *Download JSON*. On the Recovery page, the containment card reads *Affected candidates* for every incident and adds the *If every centre shared one paper* bar only when fewer than all candidates are affected: 1,640 against 3,560 for the Selangor family leak, and a single bar of 3,560 for a leak of the shared baseline viewed after independent variants were compiled.

## Papers (Typst templates)

- Automated PDF checks in `tests/test_compiler.py`: every paper and scheme of the default compile uses only DejaVuSans, DejaVuSans-Bold, DejaVuSans-Oblique and NewCMMath-Book. On a 12-question form built from six families, numbers 1–12 appear in reading order on both paper and scheme, each number shares its page and line with its `[m markah / marks]` label, every page shows `k / N` and at least one question, the header total equals the sum of marks, and the scheme shows every answer with its unit (RM, min, m/s²). zxing-cpp decodes exactly the form ID from page 1 rendered at scale 2. The candidate payload carries no `answer` key.
- Visual inspection at scale 1.2 of the paper and scheme of the Perak primary and reserve 1, and of the 12-question form: no split question and no orphan page; bilingual text in DejaVu Sans, math in New Computer Modern Math, marks, units, IDs and the QR code present; no answers on the papers. Before the templates, each 4-question paper had a second page holding only the uncalibrated notice. Now the notice is in the footer. The fourth question, with its 24 mm of working space, no longer fits on page 1, so it moves whole to page 2; schemes fit on one page.
- Page-1 geometry is unchanged: the header, the total-marks line and questions 1–3 sit at the same heights as before (for example question 1 at 261.7 pt and question 2 at 403.0 pt on the Perak paper), so the forensic crop band at 30–52 % of the page is unaffected. The browser suite passed 4 tests, with the cropped Selangor band still giving "Lead: instance". The forensics eval re-run (`--output /tmp/forensics-templates`) matched the recorded counts: 16 correct, 1 correct but coarser, 1 abstention, 2 correct abstentions, 0 false attributions.
- Multiple choice: the default compile puts one multiple-choice question on every paper: question 3 on the Perak paper, 4 on Selangor's, 1 on Sabah's, 2 on reserve 1 and 4 on reserve 2. Before the kinds were balanced per paper, Perak had none, Selangor 1, Sabah 2 and the reserves 2 and 1. For each of the 8 multiple-choice families, the question after it starts at the same height (to 0.01 pt) as when the same question is rendered as a written one, so the options row never moves later questions. PDF text checks: a paper prints the options row in recorded order (for example `A. RM 120 B. RM 60 C. RM 12000 D. RM 2120`) and no `Jawapan`; the scheme shows `Jawapan / Answer: <key> · <answer>`, and the candidate payload has no `key`. Visual inspection of the Sabah paper and scheme, reserve 1's scheme and reserve 2's paper: options in one row of four under the prompt, units on every option, no key or answer on papers, the key option in bold on schemes. The browser suite passed 4 tests, the cropped Selangor band again giving "Lead: instance". The forensics eval re-run (`--output /tmp/forensics-mcq`) matched the recorded counts again: 16, 1, 1, 2, 0. After the fairness and validation reports, a final re-run (`--output /tmp/forensics-fairness`) gave the recorded outcome for every one of the 20 cases: 16, 1, 1, 2, 0. The Sabah paper now opens with a multiple-choice question: its crop without the code still traces to that question, and its heavily blurred crop still abstains (the OCR text conflicts on numbers).
- After the variation ranges changed, every paper and scheme of the default compile was rendered again at scale 1.2. Inspected: the Selangor paper, page 1 ("4 painters take 7 hours. How many hours do 7 painters take?"), the Perak and reserve 1 schemes, and reserve 2's paper, page 1. No question is split across pages, every page is numbered, and the options rows and units are unchanged. Answers and keys appear only in the schemes. Questions 1–3 on the Perak paper still start at 261.7, 403.0 and 544.3 pt.
- After the kinds were balanced per paper, the papers and schemes of Perak, Sabah and reserve 1 were rendered again at scale 1.2 and inspected. Perak's multiple-choice interest question (`A. RM 120 B. RM 60 C. RM 12000 D. RM 2120`) sits third on page 1 and its fourth question moves whole to page 2 (`1 / 2`, `2 / 2`). Sabah's paper opens with `5(x + 9) = 75` and its four options. Reserve 1's second question is multiple choice. The schemes fit on one page each, with the key option in bold and `Jawapan / Answer: A · RM 120`, `C · 6` and `B · 32`; written answers keep their units (18 N, 95 km/h, RM 500, 500 km, 20%, 50 km/h). No paper shows a key or an answer.

## Containment (`evals/containment.py`)

The script compiles the demo request twice: as isolated variants, and with `mode: "shared"`, which gives every batch its own copy of one common paper. For each of the three primary papers and each confirmable scope (question, family, batch, storage site), the candidates whose paper carries the exposed content:

| Paper | Isolated variants | Shared-paper baseline |
|---|---:|---:|
| Perak | 1,160 | 3,560 |
| Selangor | 1,640 | 3,560 |
| Sabah | 760 | 3,560 |

Every scope gave the same count within a row, and the re-run on PostgreSQL gave the same counts. With zero shared families, every scope on a paper reaches only that paper's centres; on the shared baseline, every scope reaches all three batches. These are dependency counts for the fixture, not observed spread or resit counts.

## Forensics (`evals/forensics.py`)

39 synthetic cases from one seed-42 compilation of the current fixture (with multiple-choice questions), run through the product's analysis pipeline (`forensics/pipeline.py`) with the evidence generator the demo uses (`forensics/synthetic.py`). The script is a Pydantic Evals dataset: each case's input is one evidence file, and its expected output is the known truth (the papers, batches, questions and families the evidence shows). Two deterministic evaluators compare the pipeline's output with that truth. `outcome` labels the lead correct, correct but narrower, correct but coarser, incomplete, abstained, correct abstention or false attribution, and asserts that there is no false attribution and none to another paper. `top_k` asserts that a true item is among the first 1 and the first 3 evidence-backed candidates at every level the truth names. No model judges anything. Figures are from the Pydantic Evals report in `evals/forensics-output/report.json`, from one run on 4 December 2026 that started at load average 1.9 and ended at 14.3.

Fixtures, for each of the three primary papers (Perak, Selangor, Sabah):

- whole page: clean render, phone photo (perspective, shadow, JPEG 55), the same photo upside down, and a shaded scan;
- question 2 cropped without its code: as is, tilted 8°, and blurred (Gaussian 2.2, JPEG 40);
- a word question cropped with its digits covered and shaded (expected: family only);
- question 1 in a WhatsApp forward;
- question 3 retyped in Malay in a chat message;
- for Perak and Sabah, whose question 1 displays an equation, that equation alone as text;
- for Perak and Selangor, whose consumer mathematics family has one, a colloquial Malay paraphrase of that question.

Question 4 is printed on page 2 of every primary paper in this compilation, so the generator makes no Threads post of it. Plus a Threads post with a Perak and a Sabah question, a Perak word question with every number changed (expected: family only), and three negatives: an unrelated image, a generic instruction and an unrelated chat. That is 36 positives and 3 negatives; 29 are images and 10 are text.

| Fixture | Perak | Selangor | Sabah |
|---|---|---|---|
| Page: clean, photo, upside-down photo, shaded | 4 × whole paper | 4 × whole paper | 4 × whole paper |
| Crop of question 2: plain, tilted, blurred | 3 × question 2 | 3 × question 2 | 3 × question 2 |
| Digits covered | family `demo.money.003` | family `demo.money.002` | family `demo.money.006` |
| WhatsApp forward of question 1 | question 1 | question 1 | question 1 |
| Retyped question 3 | question 3 | question 3 | question 3 |
| Paraphrase | question 3 | question 3 | not generated |
| Equation only | question 1 | not generated | question 1 |

The two-paper Threads post led to question 2 on the Perak paper, with question 3 on the Sabah paper as a second lead. The changed-numbers question led to family `demo.variation.006`. All three negatives abstained.

| Expected | Cases | Outcome |
|---|---:|---|
| Whole paper | 12 | 12 correct |
| Question | 19 | 19 correct |
| Family | 4 | 4 correct |
| Two papers (Threads post) | 1 | 1 correct |
| Abstention (negatives) | 3 | 3 correct abstentions |
| All | 39 | 36 correct, 3 correct abstentions |

- No case was narrower, coarser, incomplete, abstained or a false attribution, so the report's *Cases not correct* table, which lists the error examples, is empty.
- Retrieval, counting a hit when a true item is among the first k evidence-backed candidates: instance top-1 35/35 and top-3 35/35 (the changed-numbers case has no true instance, and the 3 negatives have no true item at any level); family top-1 36/36 and top-3 36/36; batch top-1 36/36 and top-3 36/36.
- False attributions: 0 of 39, and 0 of 39 to another paper.
- OCR pass used for matching (29 images): the original 16 times, the corrected copy 13 times, the copy turned 180° never. On clean crops the correction changes little, so near-ties can go either way between runs.
- Semantic channel (BGE-M3): completed for 39 of 39 cases.
- Time per case, model loading excluded, starting from an empty vector cache: images median 3.9 s, maximum 5.7 s (of 29); text median 0.19 s, maximum 0.27 s (of 10). Each stem is embedded once and later cases read its vector from pgvector, so a case embeds only its own evidence text. The load average rose from 1.6 to 15.4 during the run.
- Compared with the previous recorded run, every case gave the same lead, the same other leads and the same OCR pass. The compilation ID is random per compile, so the 12 page images, which print it, were regenerated; the crops and text files are byte-identical.

On the first run against these papers, the Sabah page photo was traced to the whole Sabah paper but also listed the multiple-choice question on Reserve 1 as a second lead, a false attribution to another paper. That question (`demo.variation.002`, y varies as the square of x) differs from Sabah's (`demo.variation.001`, y varies directly as x) by two words, its wording matched at 89.8, and its three small numbers all appear in Sabah's question. An instance-level match now yields to a better-worded instance-level match of another family on the same evidence lines, as a family-level match already did (`forensics/fusion.py`, `_explained`). The figures above are from a run after that change.

The stacked-fraction limitation remains: a question displaying `x / 2 + 2 = 6` as a stacked fraction is read by OCR as the lines `212` and `+2=6`, so not every printed number is found and no line shows the equation. No primary paper in this compilation displays one.

The two paraphrases succeed only because BGE-M3 ranks the true question first: the rule needs at least two numbers, all read, semantic rank 1 and wording ≥ 50 (measured 57.1 and 60.9). Without the semantic channel they abstain. A family-level match whose evidence is already explained by an instance-level match is dropped (digit masking makes different families look alike), which keeps the Reserve 1 families out of the page results. Thresholds are recorded in the report's experiment metadata under `thresholds`.

### Vision model (`evals/forensics.py --vision qwen3-vl:2b`)

Measured on the papers compiled before multiple-choice questions were added; it was not rerun.

Rule: add a local vision model as a transcription channel only if every image finishes within 60 s and the combined outcome improves with no new false attribution. The transcript is fused as text with the OCR's decoded codes, and the combined lead stays the OCR lead unless the OCR abstained and every vision lead lies in papers the OCR evidence supports, or the OCR lead is a family and the vision lead is a question of that family. Settings: image downscaled to a 1024 px long side, temperature 0, at most 512 output tokens, `think: false`, 120 s timeout. One run, on the same shared CPU; results in `evals/forensics-output/vision-qwen3-vl-2b.json`.

| Image | Seconds | Prompt tokens | Output tokens | Transcript | OCR only | Combined |
|---|---:|---:|---:|---|---|---|
| Perak page, clean | 120.0 | – | – | timed out | correct | correct |
| Perak page photo | 116.2 | 878 | 512 | empty | correct | correct |
| Perak page photo, upside down | 50.6 | – | – | empty | correct | correct |
| Perak page, shaded | 110.5 | 782 | 512 | empty | correct | correct |
| Perak crop | 55.7 | 174 | 512 | empty | correct | correct |
| Perak crop, tilted | 55.5 | 302 | 512 | empty | correct | correct |
| Perak crop, blurred | 65.7 | 174 | 512 | empty | correct | correct |
| Perak digits covered | 58.0 | 206 | 512 | empty | correct | correct |
| Perak WhatsApp | 83.4 | 782 | 512 | empty | correct | correct |
| Perak Threads | 93.1 | 750 | 512 | empty | correct | correct |
| Selangor page, clean | 92.0 | 782 | 512 | empty | correct | correct |

The run stopped early after three consecutive images over 60 s, with 11 of 32 images done: median 83.4 s, maximum 120 s. Every answer was empty. Despite `think: false` (the model lists the thinking capability), Ollama 0.17.7 put the model's reasoning in the `thinking` field and the 512-token budget ran out before any transcript; a follow-up probe on the Perak crop confirmed this (`done_reason` length, 512 tokens of reasoning, 100 s). The upside-down photo returned an empty reply in 50.6 s without token counts. OCR alone was correct on all 11, so there was nothing to improve. **Decision:** not integrated; the product has no vision channel and the harness stays in the evaluation script.

The cases are correlated, machine-rendered and synthetically photographed; real print-and-photograph capture has not been tested.

## Studio authoring (`evals/studio.py`)

Protocol: every configuration drafts one family for each of the four objectives, twice (8 drafts), through the app's own `author()` pipeline on the synthetic curriculum: hybrid retrieval, at most three attempts with the failing checks fed back, and every deterministic gate against the 24 approved demo families. A draft passes when its last attempt passes every gate. Results with every attempt, proposal and failing check are in `evals/studio-results/`.

| Engine | Model | Weights digest | Quantization | Resident (`/api/ps`) | Drafts passing every gate | Passes at attempt 1 / 2 / 3 | Median draft | Max draft | Load average (1 min), start → end |
|---|---|---|---|---:|---:|---|---:|---:|---|
| Ollama `/api/chat`, temperatures 0.2 / 0.5 / 0.8 | qwen3:8b | `sha256:a3de86cd1c13…` | Q4_K_M, 8.2B | 5.5 GiB | 4/8 | 0 / 2 / 2 | 259.6 s | 405.5 s | 3.1 → 21.7 |
| Ollama `/api/chat`, temperatures 0.2 / 0.5 / 0.8 | qwen3:4b | `sha256:3e4cb1417446…` | Q4_K_M, 4.0B | 3.3 GiB | 0/8 | 0 / 0 / 0 | 93.9 s | 221.7 s | 19.6 → 8.8 |
| Pydantic AI 2.78 trial, temperature 0.2 | qwen3:8b | `sha256:a3de86cd1c13…` | Q4_K_M, 8.2B | 5.5 GiB | 5/8 | 0 / 2 / 3 | 169.7 s | 282.8 s | 5.4 → 18.4 |
| Pydantic AI 2.78, the app pipeline after adoption | qwen3:8b | `sha256:a3de86cd1c13…` | Q4_K_M, 8.2B | 5.5 GiB | 4/8 | 0 / 3 / 1 | 154.1 s | 223.5 s | 2.0 → 9.5 |
| — | qwen3.5:9b | not measured: `ollama pull` returned HTTP 412 (the model needs a newer Ollama than the installed 0.17.7) | | | | | | | |
| Prior baseline: `/api/chat`, two attempts, earlier prompt, one run | qwen3:8b | not recorded | Q4_K_M | | 2/4 | | 53 s and 103 s (passes) | | |

The first four rows use the same revised prompt. It was chosen with three smoke runs (qwen3:8b, one draft per objective): revision A passed 2/4, B 3/4 in 6 attempts and C 3/4 in 7 attempts, so B was kept. qwen3:8b remains the default: it is the only measured model that passes any draft, and 5.5 GiB is within the 10 GiB limit. No Pydantic AI response needed an output-parse retry and none contained a thinking part. Pass counts move by one draft between runs of the same configuration (5/8 and 4/8), so the engines are not distinguishable on pass rate at this sample size.

Latency is wall time on a CPU shared with two other workstreams; the load average rose to 21 during the native qwen3:8b run. A single qwen3:8b attempt took 50–150 s depending on load, so latency differences between rows are partly load differences.

Two recurring failures:

- *Speed, distance and time* failed in all 6 qwen3:8b drafts across the three qwen3:8b configurations. The model makes the answer a quotient of the givens: answer `t`, computed `m = d*60/v`, relation `m = d*60/v`, so `t` appears nowhere. The feedback "The relation does not contain the answer t" did not change it; in both adopted runs all three attempts returned the same 268-token proposal.
- *Consumer mathematics*, first native run: computed `s = (d + k)*t` and relation `(d + k)*t = s`, but neither stem shows `{s}`. After the feedback "The stems never state s" the model renamed `s` to `p` and still left it out of the stems.

Passing the gates is not a quality verdict. The gates keep arithmetically broken, ungrounded, duplicated and answer-revealing drafts out of the inventory; they cannot tell whether the stem asks for the answer. None of the four passing drafts of the adopted run is usable as written: two variation drafts ask for "the time taken by t students" when the answer is the number of students, and two linear-equation drafts ask for an amount of money that the stem already shows instead of the answer `m`. Relevance, meaning, BM/EN equivalence and difficulty still need the examiner, which is why every draft goes through the examiner review and its re-checked approval.

## Studio gates (`evals/studio_gates.py`)

Protocol: a Pydantic Evals dataset of 21 proposals in the shape the model returns, each with the checks it must fail. Each proposal goes through the schema validation and `assess()` that the authoring loop applies to every model attempt, for the Variation objective. Retrieval is fixed to the synthetic curriculum's variation section, and the inventory is the 24 approved demo families. No model is called. The 3 known-good proposals are the variation proposal from the backend tests, the same proposal with the answer written as a `{k}` placeholder (code writes the symbol k instead and records a note), and a version that samples the shown cost (code computes r = k*p instead and records a note). Each of the 18 known-bad proposals breaks one rule:

| Known-bad proposal | Rule | Failing checks |
|---|---|---|
| An extra `family_id` field | Code assigns IDs; no other fields | schema |
| `__import__('os')` as the relation | Only the expression language's characters | schema |
| Only the answer | Every field is present | schema |
| No source cited | At least one citation | schema |
| Cites the consumer-mathematics section | Cite only retrieved sources | citations |
| Relation `r = k*q` | Only declared names | language |
| `sqrt(k*p)` | No function calls | language |
| Relation `r = 2*p` | The relation contains the answer | language |
| "some money" in place of `RM{r}` | The context shows every given and computed value | language |
| r sampled from 1–60 with `r = k/p` | Shown values are computed from the answer | instances, answers, concealment |
| k fixed at 2 | At least 20 combinations and 5 different answers | instances, answers |
| A computed `s = k` shown in the context | The answer stays hidden | concealment |
| A copy of an approved family | No structural twin in the inventory | siblings, novelty |
| The prompt's rectangle format example | Different from the prompt's format example | novelty |
| The context adds "Calculate the cost." | The code-written question asks for the target | target |
| The answer letter k in the context | The target symbol does not leak | leakage |
| The answer unit set to km, not RM | The dimensions are consistent | units |
| The context writes its own question | Only the code-written final sentence asks | target |

Results, from `evals/studio-gates-results.json`: 3 of 3 known-good proposals accepted, with the 2 expected notes; 18 of 18 known-bad proposals rejected; the failing checks were exactly the expected ones in 21 of 21 cases, so the report's mismatch table is empty.

| Check | Expected to fail | Observed failing | Observed where expected |
|---|---:|---:|---:|
| schema | 4 | 4 | 4 |
| language | 4 | 4 | 4 |
| citations | 1 | 1 | 1 |
| instances | 2 | 2 | 2 |
| answers | 2 | 2 | 2 |
| concealment | 2 | 2 | 2 |
| siblings | 1 | 1 | 1 |
| novelty | 2 | 2 | 2 |
| target | 2 | 2 | 2 |
| leakage | 1 | 1 | 1 |
| units | 1 | 1 | 1 |

These cases show that each gate rejects the failure it is built for and lets the known-good proposals through. They do not measure how often the model makes these mistakes; `evals/studio.py` measures live drafts.

## Curriculum retrieval on the DSKP

A local copy of the KSSM DSKP Matematik Tingkatan 4 dan 5 (not in the repository) was imported with `make_pdf_source` and searched with the Studio's hybrid retrieval and the real BGE-M3 model, once per demo objective. Chunking found 127 learning standards on 37 pages in 4.4 s, every one with a carried content-standard title. Embedding the 127 chunks and the first query took 8.2 s; later queries over the cached vectors took 0.1 s. Retrieved standards from the matching DSKP topic, out of 3:

- Variation: 3 (Ubahan).
- Speed, distance and time: 3 (Graf Gerakan).
- Linear equations in one variable: 0. Form 4–5 has no such topic; the three standards came from linear inequalities in two variables.
- Consumer mathematics: 0. The DSKP's consumer topics are titled by subject (financial management, insurance, taxation), so a query on the title "Matematik pengguna" matched mathematical modelling and matrices instead.

Retrieval works when the objective's title uses the document's own vocabulary. Imported PDFs have no objective tags, so the objective filter does not help there; tagging imported standards or describing objectives in more words may help, but neither has been tried.

## Local-first (`evals/local_first.py`)

Before importing any third-party or product module, the script removes every environment variable whose name contains KEY, TOKEN, SECRET, PASSWORD or CREDENTIAL, and installs an audit hook that counts every socket connection and address lookup of its own process. PostgreSQL connections are opened by libpq, outside the hook, so the database destination is recorded from the engine URL. It then drafts one Variation family through the Studio pipeline, with a 600 s limit, and analyses the upside-down Sabah page photo twice through the forensic pipeline. A sampler reads the resident memory (RSS) of each Ollama runner and of the script's own process every 0.25 s. Results are in `evals/local-first-results.json`.

| | Measured |
|---|---|
| Run | 4 December 2026, 05:27–05:31 UTC, one run on PostgreSQL. Load average (1 min) 15.4 at the start, right after the forensic evaluation, and 8.6 at the end |
| Machine | AMD Ryzen AI 7 350 w/ Radeon 860M, 16 logical CPUs (8 cores), 27.4 GiB RAM |
| OS | Linux 6.6.87.2-microsoft-standard-WSL2 (WSL2), x86_64; Python 3.12.3; Ollama 0.17.7 |
| GPU | Not used: `size_vram` is 0 for both models |
| qwen3:8b (authoring) | 8.2B parameters, Q4_K_M; 4.87 GiB on disk, 5.52 GiB loaded; context 40,960 trained, 4,096 allocated |
| bge-m3 (embeddings) | 566.70M parameters, F16; 1.08 GiB on disk, 1.06 GiB loaded; context 8,192 trained, 4,096 allocated |
| Studio draft (Variation) | Validated at attempt 2 of at most 3, in 204.6 s. Attempt 1 took 136.0 s (1,109 prompt tokens, 317 output tokens), including loading qwen3:8b, which was not in memory before, and failed validation; attempt 2 took 66.8 s (1,507 prompt tokens, 353 output tokens). Retrieval took 0.8 s and the gates 0.9 s. Peak RSS: qwen3:8b runner 5.74 GiB, bge-m3 runner 1.27 GiB, both runners together 7.01 GiB, the script 0.26 GiB |
| Forensic run 1 | 6.4 s, including loading the OCR models into the script's process: OCR 3.8 s over two passes, BGE-M3 ranking 2.4 s. Lead: the whole Sabah paper. Peak RSS: bge-m3 runner 1.27 GiB, the script 0.60 GiB |
| Forensic run 2 | 5.4 s: OCR 3.2 s, BGE-M3 ranking 2.0 s. The same lead. Peak RSS: bge-m3 runner 1.27 GiB, the script 0.71 GiB |
| Network | 15 connections, all to 127.0.0.1:11434, and 14 address lookups, all of 127.0.0.1; the database at 127.0.0.1:5433. No other destination |
| Credentials | One variable, `VIRTUALS_API_KEY`, was set and was removed first (only names are recorded); both phases completed without it. The only credential loaded was `POSTGRES_PASSWORD` for the local database, from `.env`. No API key is needed |

Stem vectors are cached in pgvector, so an analysis embeds its evidence text and only the stems not seen before; the ranking still took about 2 s per run with qwen3:8b loaded on the same CPU. The qwen3:8b runner's peak RSS (5.74 GiB) is above the loaded size Ollama reports (5.52 GiB). Memory was sampled every 0.25 s (732 samples during the draft), so a shorter spike can be missed. The audit hook sees only the script's process, not the Ollama server's own sockets. The draft passed at its second attempt in this run; `evals/studio.py` measures pass rates and latency over 8 drafts.

## Network scale (`evals/network_scale.py`), 4 December 2026

Measured on an AMD Ryzen AI 7 350 (16 logical CPUs, 27 GiB, WSL2) at load average 1.9–2.8, with the main checkout's dev server running; CP-SAT uses one search worker. The networks are synthetic, generated with seed 7, three centres per batch and 100 to 1,200 candidates per centre; every run compiles the quick blueprint (four questions of 3, 3, 3 and 2 marks, two reserves) against the 24 demonstration families, six per objective. Wall is the whole `compile_exam` call; solver and deterministic time are CP-SAT's.

| Batches | Papers | Candidates | Shared families ≤ 0 | Shared families ≤ 1 |
|---:|---:|---:|---|---|
| 3 | 5 | 5,080 | OPTIMAL, wall 1.5 s, solver 0.54 s, deterministic 0.16 | OPTIMAL, wall 1.6 s, solver 0.84 s, deterministic 0.57 |
| 6 | 8 | 10,274 | refused before solving: 4 shortages (8 families needed per objective, 6 usable), 0.6 s | FEASIBLE at the deterministic limit, wall 10.0 s, solver 8.8 s |
| 12 | 14 | 19,215 | refused: 4 shortages, 0.5 s | FEASIBLE at the limit, wall 17.1 s, solver 12.7 s |
| 24 | 26 | 44,840 | refused: 4 shortages, 0.8 s | FEASIBLE at the limit, wall 27.9 s, solver 20.1 s |
| 48 | 50 | 92,662 | refused: 4 shortages, 0.6 s | `solver_unknown`: no solution, wall 58.4 s |

With no family shared between papers, the demonstration inventory supports at most six papers, four batches plus the two reserves; larger networks are refused by the feasibility check with one shortage per objective. Allowing one shared family per pair of papers reaches FEASIBLE, never proven optimal, up to 24 batches, and the solver time grows with the model even though the deterministic limit stays at 10 units. At 48 batches CP-SAT found no solution within its limits, so nothing is published. These limits are for this inventory and blueprint; more approved families per objective raise the zero-overlap limit. The figures are single runs on synthetic data and a shared CPU.

## Sprint 2, wave 2 regression (4 December 2026, at `main` + this sprint's working tree)

- Backend: `uv run pytest -q` — **260 passed** in 267 s against a session database. Includes the Studio changes (its post-merge suite had never been run; the two failures were test-side drift: `compile_inputs` missing `scenario_id`, and the old `printing_feasible` apply payload that REC-01 replaced with `assumptions`).
- Web unit: `pnpm test` — **393 passed** (335 after the Control Room i18n, growing to 393 as the Studio/Recovery/Network panes landed).
- Browser: `./manage.sh e2e` — **14 of 14 passed** in 1.0 m on the production build with the fake Ollama, including the full loop (source import → draft → approve → compile → text evidence → confirm idempotence → replacement apply idempotence), the phone-photo → whole-Sabah-paper → twin-inclusion → shortage journey, the resit flow, and the 390 px viewport sweep with the Studio three-pane tab collapse.
- `./manage.sh check` — API imports, typecheck and the production build all pass.

## Studio real-inference acceptance (`evals/studio_demo.py`), 4 December 2026 evening

Two runs on the quick scenario's own database (`antibocor_ai_studio`), real Ollama on the same CPU, load average 6–10 during both. Reports: `artifacts/evals/studio-demo-results.json` (qwen3:8b) and `artifacts/evals/studio-demo-qwen3-4b.json` (qwen3:4b). **Both failed: 0 of 2 formats produced an approvable draft, so `--save` wrote nothing and `studio/pregenerated/` remains empty.**

| | qwen3:8b | qwen3:4b |
|---|---|---|
| Format tries | numeric ×3, multiple_choice ×3 | numeric ×3, multiple_choice ×3 |
| Outcome | 0 validated; every draft failed its gates after up to 3 attempts (draft + 2 repairs) | 0 validated; same pattern |
| Latency per try | 203–365 s | 117–150 s |
| Throughput (600-token probe, warm, no competing runner) | 600 tokens in 58.0 s ≈ 10 tok/s | 600 tokens in 32.0 s ≈ 19 tok/s |

The failures are semantic, not just slow: the relation omitted the answer variable; marking steps did not sum from shown values to the answer; sampled parameter combinations gave zero valid instances ("compute the shown values from the answer"); distractors collided in value; and the stems asked the question too early or leaked the target. The repairs repeated the same errors. Raw generation throughput halves the time on 4B but did not change the pass outcome on these six tries.

Honest state: the deterministic gates (all 21 regression cases in `evals/studio_gates.py`) pass, and the fake-Ollama e2e demonstrates the full author → approve → compile loop, but **no real local model has yet produced an approvable family on this machine**. The pre-switch screening rule in `decisions.md` (qwen2.5:7b, gemma3:4b, llama3.1:8b on the 16 dev cases) remains the next measured step; on this evidence, prompt-side normalisation for the relation/steps gates is at least as promising a lever as the model choice. Do not present the Studio as producing validated families from live inference until a run passes.

## Compiler realism (`evals/compiler_balance.py`, `evals/compiler_scale_api.py`), 5 December 2026

Measured at load average 4–9 (six agents shared the 16-thread CPU), so wall times are inflated and vary; CP-SAT deterministic times do not. Synthetic scenarios and fixtures only. Reports are in the gitignored `artifacts/evals/`; the figures below are copied from them.

**Structural balance against the original objective** (seed 42, one worker, deterministic limit 10, same request apart from `structural_balance`):

| Scenario | Objective | Status | Wall (solver) | Deterministic | Flags |
|---|---|---|---|---|---|
| quick, original | exposure, kinds | OPTIMAL | 1.1 s (0.4) | 0.16 | 13 (kind 4, operations 4, shown values 3, answer magnitude 2) |
| quick, balanced | + 16 spreads | FEASIBLE, stopped at the limit (objective 15) | 7.6 s (7.0) | 10.0 | 9 (kind 4, operations 3, answer magnitude 2) |
| booklet, original | | OPTIMAL | 2.2 s (0.5) | 0.10 | 6 |
| booklet, balanced | | OPTIMAL (objective 6, bound 6) | 2.6 s (0.9) | 0.19 | 1 |
| structured, original | | OPTIMAL | 1.5 s (0.2) | 0.09 | 11 |
| structured, balanced | | OPTIMAL (objective 15, bound 15) | 2.4 s (1.2) | 0.60 | 5 |

The balance tier lowered the flags in all three scenarios (13→9, 6→1, 11→5) and never changed the exposure part of the objective (0 in each; asserted in `tests/test_balance.py`). On the quick fixture it is not proven optimal within the limit, so 9 flags is the best found, not a bound. Through the API (below) the state preset (6 papers) shows no flag change from balance (13 and 13; FEASIBLE with bound 11 against objective 22), and the 12-paper national preset stays FEASIBLE either way (14 flags both). Flags remain a structural comparison, not a difficulty or equivalence measure.

**API-level compile (solve, six PDFs per three papers, storage, response) per scenario,** original objective then balanced (HTTP seconds; solver seconds in brackets):

| Scenario | Papers × questions | Original | Balanced | Paper PDF |
|---|---|---|---|---|
| quick | 5 × 4 | 2.8 s (0.6, OPTIMAL) | 18.3 s (15.9, FEASIBLE) | 2 pages |
| booklet | 3 × 20 | 19.0 s (1.7, OPTIMAL) | 12.8 s (2.0, OPTIMAL) | 6 pages |
| structured | 3 × 7 (3 structured) | 4.8 s (0.3, OPTIMAL) | 6.8 s (1.4, OPTIMAL) | 4 pages |
| state | 6 × 4 | 2.9 s (0.8, OPTIMAL) | 15.6 s (13.1, FEASIBLE) | 2 pages |
| national | 12 × 4 | 29.6 s (26.0, FEASIBLE, bound 0) | 43.4 s (39.8, FEASIBLE) | 2 pages |
| generated, 24 batches | | refused in 0.9 s: 26 families needed per objective, 6 usable | same | |

Once compiled, `GET /api/scenario` (the whole workspace payload the UI reads) took 0.16–0.5 s for 104–277 kB; one paper PDF fetch 0.01–0.05 s; a validation report 0.04–0.26 s; the print package 0.07–0.38 s. The booklet's 12.8–19 s HTTP time with 1.7–2.0 s of solving is mostly PDF generation and persistence under load (six Typst renders), which is serial in one process and not changed in this sprint. In the browser (Playwright, production build, same shared CPU), clicking Compile on the 20-question booklet to three papers on screen took 6.9 s, and a reload of the compile page with those papers took 1.9 s; the specs record these as annotations without a pass or fail budget.

A search that finds no papers within its limit returns `solver_unknown` (HTTP 422, nothing published); `deterministic_time_limit` is a compile option (at most 60). At 0.001 units the national preset gives `solver_unknown`. The solver proves neither optimality nor infeasibility for the 12-paper national compile at the default limit.

**Inventory plan** (`POST /api/inventory-plan`, 5 deterministic seconds per variant): quick needs 5 families per objective and has 6 (solver OPTIMAL in 1.2 s); the booklet needs 15 and has 15 (OPTIMAL, 0.9 s), so it has no spare; the national preset needs 12 independent families per objective without sharing and has 6 (24 missing, solver `infeasible`), and with one shared family allowed the lower bound is met and the solver found papers for all 12 (FEASIBLE, not proven best, 8.6 s). That national result is feasibility with the demonstration inventory under a policy that lets papers share a family; the 60,000 candidates are not isolated from one another.

Recovery replacement replay is deferred; a stored original compilation replays exactly with or without the balance tier (`tests/test_balance.py`).

## Not yet measured

Real photographs and real social-media captures, stacked fractions and handwriting in evidence, other OCR engines, BGE-M3 retrieval quality beyond these 39 cases and the four DSKP queries above, timings on an unshared CPU, larger vision models or a vision model with a working thinking switch, clean-machine setup, Studio authoring on an imported DSKP source, local models larger than 8B, the Ollama server's own network connections (the local-first benchmark sees only its own process), and examiner review of the seed families.

## Local authoring smoke, 5 December 2026

On this machine, the authoring pipeline was exercised with the fixed development briefs for linear numeric and variation multiple choice. Qwen3 8B and Qwen2.5 7B each passed 0 of 2 drafts through all deterministic gates. After adding explicit context-value guidance to step and distractor repairs, a further Qwen3 8B linear numeric attempt passed 0 of 1. The failed drafts and checks are retained in `artifacts/evals/studio-current-smoke.json`, `studio-alternative-smoke.json`, and `studio-guidance-smoke.json`. These are small smoke checks on a shared CPU while other tests ran, not a controlled benchmark or an estimate of examiner usability. No model default or validation threshold was changed; examiner review remains necessary.

The same integration pass ran 314 backend tests, the later focused resilience and authoring checks, 402 frontend unit tests and 23 production-build browser tests successfully. The browser tests use fake Ollama and a separate database. A prior browser run encountered a transient `ERR_NETWORK_CHANGED`; the exact cause is not established. The new synthetic text holdout is described in [evals/README.md](../evals/README.md#forensics-holdout).

## Staged authoring smoke, 5 December 2026

An isolated `antibocor_eval_staged_1205` database was seeded for `evals/studio.py --executor staged` using the real local `qwen3:8b` model as an Ollama stand-in for the browser executor. The two development cases were `dev-linear-mcq-1` and `dev-motion-numeric-1`; both passed automatic gates in 50.7 s and 45.4 s respectively. The motion case used explicitly flagged deterministic wording after two model-wording failures, and the linear case was flagged as sharing a mathematical structure with existing inventory. No examiner usability or bilingual-equivalence judgement was made. The ignored report is `artifacts/evals/staged-cpu-smoke.json` in this worktree; it is a small CPU smoke, not a WebGPU benchmark or a quality estimate.

## Native Windows WebGPU authoring, 5 December 2026

Native Chrome 158 on the AMD Radeon 860M used a non-fallback WebGPU adapter with `shader-f16`; the application, API and an evaluation-only database remained in WSL. The pinned Qwen3 4B WebLLM weights downloaded into a separate Chrome profile. Cold download and initialization took 112.5 s and browser storage grew by approximately 2.28 GB. The library deliberately prefixes output with an empty thinking block when thinking is disabled. The first run therefore failed all JSON parses; the server and benchmark were updated to remove only that exact empty marker for validation while preserving the raw output and recording the normalization. Nonempty reasoning is still rejected.

In the subsequent cached run, initialization took 15.1 s. All 14 warmed schema cases passed, median stage time was 10.1 s, median decoding was 12.5 tokens/s, and the largest observed main-thread long task was 169 ms. This is a small schema/runtime test, not a semantic-quality verdict. The model chose a monetary linear pattern for all three simplified unsupported circular-garden prompts. Windows counters sampled after generation began showed up to 12.46 GB shared and 0.41 GB dedicated adapter usage across the system, and 11.62 GB shared for the isolated Chrome GPU process. These are not necessarily exclusive or simultaneous model allocations and sampling missed the start, so peak model-only memory and the 6 GB criterion remain undetermined.

An actual browser-authored museum-ticket draft passed the server gates in 21.3 s after two model requests, but its wording required correction. In the isolated scenario, an operator made a simulated edit and approval, compiled the approved family into an independently validated PDF, submitted synthetic leaked text, confirmed its exact instance/family and applied a reserve. The resulting active assignment changed as expected. This is an engineering demonstration, not an independent examiner review, and the server still used Ollama for embeddings.

A separate eight-case development screen across four objectives and two formats produced four gate passes and four failed drafts. Engineering inspection found all four passes changed a requested target or situation, so none is claimed usable without correction. Targeted server checks were added for the observed invented fixed fee, wrong unit-price target, non-monetary variation, and service-charge-as-tax substitutions. A four-case real-browser retest rejected all four previous mismatches; the model itself declined the service-charge case. A supported booking-fee brief still passed in 26.5 s, but its bilingual wording required editing. These lexical safeguards cover only the observed cases and cannot prove semantic equivalence. Browser authoring remains experimental and examiner review remains required.

Untracked local evidence in this worktree: `artifacts/evals/webgpu-cold-windows.json`, `webgpu-warm-windows.json`, `webgpu-studio-draft-v2.json`, `webgpu-studio-approval.json`, `webgpu-unsupported-brief.json`, `webgpu-dev-screen.json`, `webgpu-semantic-retest.json`, `webgpu-semantic-positive.json` and the Windows counter samples. The browser cache belongs to the isolated Chrome profile and origin; a different profile or address needs its own download.

## Physical capture kit and simulated-degradation evaluation (FOR-R1, FOR-R2), 5 December 2026

**Real-photo measurement is BLOCKED-ON-OWNER.** No phone photograph exists. Everything below that was run is a **synthetic simulation**: OpenCV transforms (perspective, blur, shadow, low light, messaging JPEG recompression, finger occlusion, side-by-side papers, image-only PDF, pasted QR) applied to rendered pages of the original synthetic quick and booklet forms. It is not evidence about phone cameras, printers or paper.

Tools (all under `./manage.sh eval ...`, scripts in `evals/`):

- `capture-kit prepare --out DIR` compiles the quick demonstration and the 20-question booklet (printed seed 20261205), renders the forms with the Typst compiler path, and writes the PDFs, `kit.json` (ground truth: printed compilation, an independent unseen compilation with seed 20261206, page and content tags of every question), `manifest.template.json` (24 planned captures) and `CHECKLIST.md`. Two shared sheets are included: a number and notation probe (fractions, grouped numbers, decimals, notation, percentages) and an unrelated practice sheet. The generated questions contain notation but no fractions, grouped numbers or decimals, so those are measured on the probe sheet only.
- `capture-kit simulate --kit DIR --out DIR` writes the simulated images and `manifest.json`; every row has `source: "simulated"`.
- `forensics-capture --kit DIR --captures DIR [--manifest FILE] [--semantic on|off]` runs each file through OCR, QR decoding and perspective correction once, then fuses against two contexts: `current` (the printed compilation) and `unseen` (the independent compilation, printed papers kept as historical forms: changed instance, same family; historical recovery; lookalike rejection). It reports attribution (correct, partial, incorrect, abstained), lead granularity, input type, source, each capture condition, historical recovery, probe line accuracy, semantic status, and cold and warm latency. The semantic channel is off by default and its status is recorded; it is called only through `semantic_match`.

### Owner steps (real photographs)

1. `./manage.sh eval capture-kit prepare --out artifacts/evals/kit` (the kit is deterministic, so rerunning reproduces it).
2. Print every PDF in `kit/pdf` single-sided on A4 at 100% scale. Read `kit/CHECKLIST.md`.
3. Photograph each planned situation with one or more real phones, keep the unedited originals, put the files in one folder, copy `manifest.template.json` to `manifest.json` there, and fill `file`, `device`, `captured_at`, `notes`; set `consent_no_personal_data` to true; delete rows you did not capture. Aim for at least 20 varied captures plus the negatives and report the actual count. Do not photograph people or personal material.
4. Do not tune matching on this set. Run `./manage.sh eval forensics-capture --kit artifacts/evals/kit --captures <folder> --manifest <folder>/manifest.json`. The report keeps `real_photo_only` separate from any simulated rows.

### Simulated run (25 files: 24 planned rows plus one pasted-QR conflict; semantic channel off)

Evidence is a diagnostic from correlated synthetic cases, not an accuracy estimate. The first run exposed matching failures in the `unseen` context. When several question families matched by wording on a page but were printed on different papers, `fusion._lead` abstained ("Several question families match on different papers"), although each family was evidence-backed. It now returns each family as a lead and states that no single paper is identified. Nothing else changed: thresholds, the instance and paper rules and the immutable original evidence are untouched.

| `unseen` context, 20 positive captures | Before | After |
| --- | --- | --- |
| Correct family lead | 8 | 19 |
| Abstained | 12 | 1 |
| JPEG: correct / abstained (of 18) | 8 / 10 | 17 / 1 |
| PDF (image pages): correct / abstained (of 2) | 0 / 2 | 2 / 0 |
| Unrelated lookalikes and probe (8): correct abstention | 8 | 8 |
| Printed paper recovered as historical form (20) | 20 | 20 |

`current` context (printed compilation), unchanged by the fix: 5 of 5 single-question crops correct (instance), 11 of 13 whole-page captures correct at paper level and 2 narrower (a blurred page led at instance level, counted as partial), 1 of 2 two-paper captures complete, the pasted-QR conflict abstained with its contradiction, 8 of 8 unrelated captures abstained. Probe sheet, read from the clean and angled renders: every fraction, grouped, decimal, notation and percentage line was recovered exactly (20 of 20 line readings: 10 lines on each of two renders). Latency of extraction (OCR passes, CPU): cold first file 4.6 to 6.0 s, warm median 4.7 s, maximum 20.7 to 24.6 s for a three-page image PDF; the same-file rerun varied between 4.4 s and 7.6 s because the machine was shared.

Remaining observed failure: `quick-two-papers` in the `unseen` context found no question above threshold (the side-by-side layout mixes lines from two papers) and `booklet-two-papers` in `current` reported one of two papers. They were not tuned further.

Limits: PDF evidence is limited to 3 pages and the historical search to 25 papers, so a result never implies an exhaustive search. Semantic-provider degradation was not measured here: the semantic channel was off, so these results show only the lexical and QR path; run with `--semantic on` after the embedding provider lands. No vision model was added.
