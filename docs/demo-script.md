# Live walkthrough for judges

The core loop takes about six minutes: compile, detect, recover with a reserve, recover with a replacement, and run out of families. Authoring the missing family with the local model adds about three minutes. For the three-minute pitch, use only steps 2 to 4; the [pitch](pitch.md) says which clicks fall on which lines.

Earlier notes reference commit `9941d0a`, which is unavailable in this checkout. Rehearse the whole script on the build you submit, and verify its labels, counts and file names ([submission checklist](submission-checklist.md#before-the-deadline)).

The following waits are historical measurements made before the latest correctness changes, on the CPU-only development laptop on 4 December 2026; remeasure on the submitted build: compiling takes about 1.5 s, a forensic run on an image 7–16 s depending on CPU load ([evaluation](evaluation.md#forensics-evalsforensicspy)), and a reserve check or replacement preview under 0.2 s. Studio drafts took a median of 154 s (maximum 224 s) in the measured run ([evaluation](evaluation.md#studio-authoring-evalsstudiopy), `evals/studio-results/qwen3-8b.json`).

## Before judges arrive

1. Set `OLLAMA_KEEP_ALIVE=2h` in the Ollama server's environment and restart it, so the models stay loaded between visits; by default Ollama unloads a model five minutes after its last use. Then start the API and the web app as in the [README](../README.md#start).
2. Open http://127.0.0.1:5173. The header must read **Local AI ready · qwen3:8b + bge-m3**.
3. Warm the models: click **Compile papers**, then **Detect** → **Unrelated viral image**, then **Author** → **Draft a new family** and wait for it to finish.
4. Click **Reset** in the header and confirm. Reset clears every incident and every AI-drafted family, and the Control room shows **Start here**.
5. Keep three things open in other windows: the playable recording (paused at the start), `evals/studio-results/qwen3-8b.json` (historical), and [evaluation.md](evaluation.md).

Reset again before each new judge.

## Walkthrough

### 1. Control room · 0:00–0:30

No click. The map shows three vaults, each supplying one batch of two centres: Perak 1,160, Selangor 1,640 and Sabah 760 synthetic candidates (3,560 in total), plus the National reserve store.

Say: the real SPM 2026 leak was traced through printed codes to one vault in Ipoh, and every candidate registered for the affected papers will re-sit them or sit them later ([facts](facts.md) F3, F6). This network is synthetic.

### 2. Compile · 0:30–1:30

1. Click **Compile papers** on the Start here card. The Isolation card appears: 5 papers, 0 shared families, 3,560 candidates. The header now shows the demonstration paper code and the days left before its sitting.
2. Click **Compile** in the header. Five cards (Perak, Selangor, Sabah, Reserve 1, Reserve 2), each with four bilingual questions and 11 marks. The overlap matrix is all zeros, and the solver line reads `OPTIMAL … objective 0 … seed 42`.
3. On the Selangor card click **Paper PDF**. In the new tab, show the QR code, the variant, the centres it is for, where it is held, the SYNTHETIC banner and the footer saying the items are uncalibrated. Then open **Marking scheme**: the answers appear only there.

Judge's choice: set **Sealed reserves** to 5 and click **Compile again**. The red box says **Nothing was published.** Each objective needs 8 independent families and has 6, with links to author more. Set the field back to 2.

Do not run **Compile again** with a feasible setting during the walkthrough. It replaces the papers, and the later steps assume the seed 42 papers.

### 3. Detect a cropped screenshot · 1:30–2:45

1. Click **Detect**, then **Cropped question, code cut off**.
2. The Forensic run streams its AG-UI steps with their durations: Decode printed codes, OCR the evidence as received, Derive a corrected copy with OpenCV, OCR the corrected copy, OCR the copy turned 180°, Match wording, numbers, equations and codes, Multilingual semantic retrieval, Fuse channels into ranked leads, Save forensic report. The whole run takes 7–16 s.
3. Show the evidence tag **Seen before the sitting**, the OCR text, **No printed code decoded; identification relies on the question content.**, the Selangor question at the top of the matches, the line **Lead: instance …**, and the semantic line from bge-m3.
4. The panel **What exactly was compromised?** offers four scopes. Each shows 1,640 candidates and 1 batch, because nothing on the Selangor paper appears on any other paper.
5. Click **Everything in this storage site**. The app opens Recover.

Say: the match is a lead for the examiner, never an accusation. The confirmation is simulated and not authenticated.

### 4. Recover with a sealed reserve · 2:45–3:45

1. Show the stamp **Selangor vault 02** and the map, where Selangor vault 02 is marked Breach and the Selangor batch Exposed.
2. Show the bars: **With isolated variants 1,640** against **If every centre shared one paper 3,560** (46%). The table lists Shah Alam centre 880 and Klang centre 760.
3. Optional: expand **Dependency graph from the manifest**.
4. Under Option A click **Check eligible reserves**. Reserve 1 and Reserve 2 are listed as sharing no question or family with the exposure.
5. Choose **Reserve 1**. The radio label is the examiner's statement that the reserve was protected separately. Click **Activate reserve**.
6. **Sealed reserve activated.** shows Selangor moving from its paper to Reserve 1. Click **New paper** to open the reserve PDF.

Say: the software cannot check a physical store, so the examiner affirms it. Printing and delivery stay with the authority.

### 5. A family leak and a replacement paper · 3:45–4:45

1. Click **Detect**, then **Question retyped in a chat**. A Malay chat message, traced in about 2–3 s to the Sabah consumer mathematics question.
2. Click **Its question family** (760 candidates, 1 batch).
3. In Recover, Option A still offers Reserve 2. Use Option B instead: click **Compile preview**. The replacement's four questions appear; its consumer mathematics question comes from the only spare family.
4. Tick **I have verified that printing and delivery to Sabah are feasible in time.** and click **Apply replacement**. **Replacement paper assigned.** Click **New paper**.

Say: the same compiler makes the replacement. It excludes the exposed family, every family on a paper in use, and every sealed reserve.

### 6. Running out of independent families · 4:45–5:30

1. Click **Detect**, then **Phone photo of a full page**: a rotated, blurred photo of the Perak page, analysed in about 5–6 s. The printed code is decoded: **Printed code identifies the Perak paper, held at Perak vault 01**.
2. Click **The whole paper for this batch** (1,160 candidates).
3. Under Option B click **Compile preview**: **Not enough independent families remain. Authority intervention is required until more are approved.** and a button **Author 1 Consumer mathematics family**.

Say: Reserve 2 can still cover Perak today. A replacement cannot be compiled, because every consumer mathematics family is exposed, on a paper in use, or sealed in reserve. The engine refuses rather than relax isolation.

### 7. Author the missing family · 5:30–8:30

1. Click **Author 1 Consumer mathematics family**. The Author page opens with Consumer mathematics selected.
2. Click **Draft a new family**. The Authoring run shows: Embed curriculum chunks (BGE-M3), Retrieve curriculum sources, Local model drafts a family, Code checks the draft, and, if a check failed, Model revises using the failed checks and Code checks the revision (at most three attempts); then Save draft for examiner review and Compose review surface.
3. While it runs, explain the gates: schema, citations that match the retrieved source, the family language rules, SymPy solving every sampled question independently, and the sibling and novelty checks. Keep this tab open: the run's progress shows only on this page.
4. When the draft passes, the A2UI review surface and the **Examiner review** card appear: the relation, the parameter ranges, how many sampled combinations SymPy solved, and sample questions with answers. Read one sample aloud.
5. If it makes sense, click **Approve family**. The inventory now shows it as **AI drafted · examiner approved**. If the wording is off, edit it, click **Save and re-check**, then approve the new version; if it does not make sense, click **Reject** and say why. None of the four passing drafts in the measured run was usable as written ([evaluation](evaluation.md#studio-authoring-evalsstudiopy)).
6. After an approval, click **Recover**, then **Compile preview**. The replacement now uses the AI-drafted family. Tick the delivery box and click **Apply replacement**.

## Judge's choices

At any point after step 2:

- **Unrelated viral image** abstains: **Abstained: No candidate met the lexical matching threshold.** and **The evidence does not trace to any paper in use. Nothing to confirm.**
- Judges can upload their own synthetic file under **Photo, screenshot, PDF or text** (PNG, JPEG, PDF or plain text, up to 8 MiB), for example a phone photo of a paper on screen or a PDF from the Compile page, and click **Analyse evidence**.
- For a leak found after a sitting, as with Mathematics Paper 2 in 2026 ([facts](facts.md) F9), tick **This paper has already been sat** before confirming a scope. Recover then shows **Recommended resit scope**: the affected centres and candidates, how many sat unexposed papers, and an option to compile a resit paper. The demonstration sitting is on 14 December 2026, so the evidence tag still reads **Seen before the sitting**.

## Fallbacks

- **The local model is slow.** Start the draft, keep the Author tab open and explain the gates. At two and a half minutes, move on: open `evals/studio-results/qwen3-8b.json` and say it is the measured run of 4 December, in which 4 of 8 drafts passed every gate. Come back to the tab before the judges leave.
- **The draft fails every attempt.** Show the failed checks in the run and under **Authoring history** (marked "failed checks"). This is the code-verifies story: the inventory stays short and Recover keeps refusing. Draft again if there is time.
- **Ollama is not running** (the header reads **Local AI unavailable**). Compile, Detect and Recover still work: OCR, printed codes and text matching do not need Ollama, and the semantic line reports that it is unavailable. Skip step 7 or play that part of the recording.
- **The page says "The local API is not reachable."** Restart the API as in the README and click **Try again**. If it fails again, switch to the recording.
- **Anything else looks wrong.** Click **Reset** and restart from step 2; it takes about a minute to get back to step 4.
- **The playable recording** is this script, steps 1 to 7, recorded on the submitted build with the header visible. Say that it is a recording of the real app.
