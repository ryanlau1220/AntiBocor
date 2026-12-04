# Three-minute pitch

The spoken text is the quoted blocks: 421 words, about three minutes at 140 words per minute. The timing follows the allocation in HANDOFF section 11. Live beats use the app as described in the [demo script](demo-script.md); start from a reset Control room with slides on a second screen.

Sources: F and D numbers refer to [facts](facts.md). Measured results come from the [evaluation notes](evaluation.md), are synthetic and were recorded before the latest correctness changes; rerun them before submission. Design facts come from the [implementation decisions](decisions.md) and the [README](../README.md). Earlier notes reference commit `9941d0a`, which is unavailable in this checkout. Recheck numbers and labels against the submitted build ([submission checklist](submission-checklist.md#before-the-deadline)).

## 0:00–0:15 · The problem

**Show:** slide with "one vault in Ipoh", "407,225 Mathematics candidates" and their sources.

> On 2 December, the Examinations Syndicate said the leaked SPM papers carried codes from one vault in Ipoh. Yet all 407,225 Mathematics candidates must re-sit Paper 2. Why should one breached vault decide for all of them?

**Sources:** codes and one vault: F6. Every registered candidate re-sits: F3. Mathematics count: F4 (one subject only; D3). No re-sit dates are given: D1.

## 0:15–0:40 · What AntiBocor does, and where the AI is

**Show:** slide "AI authors. Code verifies. Humans authorize. The system recovers."

> AntiBocor compiles a different paper for every vault, so a breach exposes only what that vault held. AI authors: a local model drafts bilingual question families from a synthetic curriculum. Code verifies: SymPy independently solves every sampled question. Humans authorize: an examiner approves each drafted family. The system recovers: OCR and bilingual matching trace evidence back to its paper.

**Sources:** isolation per storage site: [Containment](evaluation.md#containment-evalscontainmentpy). Local model, typed family language and SymPy validation: [decisions, Domain and Technology](decisions.md#domain) and [Automated tests](evaluation.md#automated-tests). The curriculum source `synthetic-curriculum-v2` states that it is not an official Malaysian curriculum ([ATTRIBUTION, Data](../ATTRIBUTION.md#data)). Examiner approval of drafted families: [README, Demonstration](../README.md#demonstration), step 5; the 24 seed families have not been reviewed by an examiner; their precise authorship remains to be confirmed ([Not yet measured](evaluation.md#not-yet-measured)). Tracing: RapidOCR reads the evidence, then lexical matching against the Malay and English text of every printed question, checked against any decoded code, finds its paper ([forensic pipeline](../apps/api/antibocor/forensics/pipeline.py); [decisions, Technology](decisions.md#technology)). BGE-M3 adds a separate semantic ranking measured only on small synthetic cases and limited DSKP queries ([Not yet measured](evaluation.md#not-yet-measured)).

## 0:40–1:15 · Compile, with the fairness checks

**Show (live):**
1. Control room: click **Compile papers**.
2. Click **Compile** in the header: five paper cards and the all-zero overlap matrix.
3. If time allows, open one **Paper PDF**.

> Three vaults supply six synthetic centres, and two sealed reserves sit in a separate store. OR-Tools CP-SAT selects all five papers at once from one blueprint. The overlap matrix is all zeros: no shared question and no shared question family. Every paper has the same objectives and marks, a QR code and a separate marking scheme. Fairness here is structural only: the items are uncalibrated, so we claim no psychometric equivalence. Ask for more reserves than the inventory allows, and nothing is published.

**Sources:** three vaults, three batches of two centres, and five papers from one blueprint with CP-SAT: [README, Demonstration](../README.md#demonstration) and [decisions, Domain](decisions.md#domain). Zero shared families or questions, answers only in marking schemes, QR decoding and structured shortages: [Automated tests](evaluation.md#automated-tests); the same test checks that every paper has all four objectives and the same marks ([test_compiler.py](../apps/api/tests/test_compiler.py)). No calibration: [decisions, Not implemented](decisions.md#not-implemented-or-not-verified).

## 1:15–2:10 · Live forensic match and recovery

**Show (live):**
1. Click **Detect**, then **Cropped question, code cut off**. The forensic run streams its steps in about 7–16 seconds, depending on CPU load.
2. Point at the lead and at "No printed code decoded".
3. Click **Everything in this storage site** (1,640). The app opens Recover.
4. Point at the containment bars: 1,640 against 3,560.
5. Click **Check eligible reserves**, choose **Reserve 1**, click **Activate reserve**.

> Now a leak. A screenshot with the printed code cut away. Each step streams live as an AG-UI event: OCR, matching against every printed question, multilingual retrieval. Because every variant differs, the question alone identifies its paper: Selangor's. That is a lead for an examiner, never an accusation. The examiner confirms the scope, and every option shows who depends on it. Even with the whole Selangor vault compromised, only its 1,640 synthetic candidates depend on the exposed content, against all 3,560 if every centre shared one paper. Before the sitting, a sealed reserve that shares nothing with the exposure replaces their paper. Everyone else sits their own. When independent families run out, the engine refuses and sends the examiner to the Studio.

**Sources:** a crop without its code traced correctly: [Forensics](evaluation.md#forensics-evalsforensicspy); the browser test traces this sample to Selangor vault 02 and 1,640 candidates ([recovery.spec.ts](../apps/web/tests/recovery.spec.ts)). The examiner chooses the scope, and each option shows its candidates: [README, Demonstration](../README.md#demonstration), step 3. 1,640 against 3,560 for the Selangor paper: [Containment](evaluation.md#containment-evalscontainmentpy). Reserve independence, AG-UI event sequences, and replacement, shortage and AI-drafted family: [Automated tests](evaluation.md#automated-tests).

## 2:10–2:40 · Results and limits

**Show:** slide with the measured results, labelled "synthetic fixtures".

> Measured on synthetic fixtures only: 122 backend and 7 browser tests pass. All 36 forensic cases with a true answer traced to the right paper, question or family; all 3 unrelated cases abstained, and none of the 39 pointed to another paper. The local model passed every gate in 4 of 8 drafts, and none of the four was usable as written, which is why an examiner decides. Real photographs, calibration and authentication are not done.

**Sources:** test counts: [Automated tests](evaluation.md#automated-tests). Forensic cases: [Forensics](evaluation.md#forensics-evalsforensicspy) and [evals/forensics.py](../evals/forensics.py). Drafts: [Studio authoring](evaluation.md#studio-authoring-evalsstudiopy). Limits: [Not yet measured](evaluation.md#not-yet-measured) and [decisions, Not implemented](decisions.md#not-implemented-or-not-verified).

## 2:40–3:00 · Next step and close

**Show:** closing slide with the tagline.

> Next: a pilot with examiners on retired, authorised papers, measuring authoring workload, printing logistics and calibration before any live use. AntiBocor does not stop leaks. It limits what one breached vault can expose, and recovery reaches only the centres that depend on it. Protect the paper. Protect the future.

**Sources:** the pilot is a plan, not a result. Containment and recovery scope: [Containment](evaluation.md#containment-evalscontainmentpy).

## If the live demo stalls

Keep talking and switch to the playable recording at the same beat, and say that it is a recording of the real app. The other fallbacks are in the [demo script](demo-script.md#fallbacks).
