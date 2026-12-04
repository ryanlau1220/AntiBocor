# Prepared answers for judges' questions

The Q&A lasts three minutes, so each answer opens with one sentence that can stand alone. F numbers refer to [facts](facts.md); measured results come from the [evaluation notes](evaluation.md), are synthetic and were recorded before the latest correctness changes; rerun them before submission.

## Fairness and equating

**If every vault gets a different paper, how are the grades fair?**

Today AntiBocor enforces the same blueprint objectives and marks, reports structural differences, and does not establish psychometric parity. The compiler tests check the blueprint. Every item is marked uncalibrated, and each PDF states that psychometric equivalence is not established. Real equating needs calibrated item statistics, for example from pretesting families, and a linking design chosen by the authority's psychometricians. There is a genuine tension: linking designs often rely on anchor items, identical questions that appear on several papers, and identical questions are exactly what isolation removes. Assigning variants by region also mixes paper difficulty with regional differences. The trade-off is a visible setting, not a hidden default: **Shared questions allowed between papers** on the Compile page, next to **Shared families allowed between papers**, both 0 by default. Both are caps, so an anchor question needs both raised, and the compiler still minimises overlap rather than placing anchors on purpose. The system never adjusts grades. A re-sit after any leak needs a new paper that must be comparable to the original, so the question exists today too.

*Evidence:* [test_compiler.py](../apps/api/tests/test_compiler.py); the overlap caps and penalties in [compiler/service.py](../apps/api/antibocor/compiler/service.py); [decisions, Not implemented](decisions.md#not-implemented-or-not-verified).

## Insider leaks

**The 2026 leak came from inside a vault. Does AntiBocor stop insiders?**

No. Nothing in AntiBocor stops a person with access from photographing a paper. In 2026 the LP found the vault's two-person rule breached (F7), which is a physical-control failure. What AntiBocor changes is the reach. An insider at one storage site can expose only the papers stored there. A cropped photo can lead to a paper even when the code is cut off; ambiguous evidence may require abstention and review. Everything exposed is excluded from later papers, and a reserve that carries any of it can no longer be activated. What it does not protect: the central question bank and the compiler become the most valuable targets, and the prototype has no authentication, roles or tamper-proof audit to protect them; it records application-level decisions. An insider with access to the whole inventory could leak every family. The same holds for central printing and packing, which every variant and every reserve pass through: a breach at the press or in the packing room exposes all of them, and AntiBocor does not contain it. AntiBocor also does not watch social media; someone has to submit the evidence.

*Evidence:* [Forensics](evaluation.md#forensics-evalsforensicspy); [decisions, Not implemented](decisions.md#not-implemented-or-not-verified).

## Printing cost and logistics

**Printing several different papers costs more. Can a national exam afford that?**

The number of candidate copies stays the same: each candidate still receives one paper. The work that grows is per variant: typesetting and proofreading each one, a marking scheme for each, packing the right variant for the right centres, and printing sealed reserves in advance. Variants are per storage site, not per candidate, so the authority decides how many to run. The top of every paper shows its variant, the centres it is for and where it is held, next to a QR code, so a centre can check that it received the right variant. We have not measured costs, and we present no savings. The comparison in the evaluation counts which synthetic candidates depend on exposed content; it says nothing about money.

*Evidence:* the page header in [pdf.py](../apps/api/antibocor/compiler/pdf.py); [Containment](evaluation.md#containment-evalscontainmentpy).

## Examiner workload and the AI's role

**Isolation needs many more questions. Who writes them, and what does the AI do?**

Isolation needs one independent family per paper per objective, and that is the real cost of the design. Five papers and four objectives need 20 families; the fixture has 24, so each objective keeps one spare, and the Studio shows each objective's shortfall. The local model drafts a family in a typed expression language, grounded in a synthetic curriculum source. Code then checks the schema and citations, applies the language rules, solves sampled questions with SymPy, and rejects siblings and near-copies of existing families. An examiner approves or rejects what remains. In the measured run of the adopted configuration, qwen3:8b passed every gate in 4 of 8 drafts with a median of 154 s per draft, and none of the four was usable as written, so an examiner must edit or reject them. The AI is meant to cut drafting time; we have not measured that, and it does not replace review. One approved family yields many question instances, so examiners review families, not every question.

*Evidence:* [decisions, Domain](decisions.md#domain); [Studio authoring](evaluation.md#studio-authoring-evalsstudiopy).

## Local or cloud models

**Why run a small local model when a cloud model would write better questions?**

Confidential papers should not leave the authority's machines, so everything runs locally and offline. The event provides no API tokens, and the whole loop runs on a CPU-only laptop. The cost is speed and quality: a median of 154 s per draft, and 4 of 8 drafts passing. A larger local model or a cloud model would likely do better, but neither has been tested. A cloud option would have to be an explicit opt-in for synthetic or authorised material, never a silent fallback. The compiler and the recovery engine use no model at all. Forensics needs only the local OCR models; its semantic channel through Ollama is optional, so detection keeps working if Ollama is down.

*Evidence:* [decisions, Technology](decisions.md#technology); [Studio authoring](evaluation.md#studio-authoring-evalsstudiopy); [demo script, Fallbacks](demo-script.md#fallbacks).

## What "secure" means here

**You call it a Secure Exam Compiler, but there is no login.**

"Secure" names the property the compiler is built for, not access control. No paper shares a question or a question family with another, so one breach exposes as little as possible, nothing exposed is used again, and impossible requests publish nothing. The prototype has no login, roles, encryption, signatures or tamper-proof audit. Approvals and confirmations are simulated, file hashes are integrity checks for the demo, and it must run on localhost with synthetic data only. A real deployment needs authentication, roles, key management and audit on top of the existing physical controls, such as the two-person vault rule.

*Evidence:* [README](../README.md); [decisions, Not implemented](decisions.md#not-implemented-or-not-verified).

## Prior art

**Exam boards already use multiple sets, codes and reserve papers. What is new?**

None of the parts is new, and we claim no first. CBSE's examination bye-laws allow multiple sets of question papers for the same examination. In 2019 CBSE reintroduced multiple sets, reordering the questions and adding up to 30% new ones in some sets, added QR codes to trace leaks and kept encrypted backup papers ready. The LP's own printed codes traced the 2026 leak to one vault (F6). Automated test assembly already uses optimisation solvers to build parallel forms from an item bank under blueprint, overlap and exposure constraints, partly to counter cheating and leaks. Linear on-the-fly testing gives each candidate a different form built to the same specification, and platforms such as Assess.ai combine automated item generation with automated test assembly. Research on automatic item generation manages item models, the equivalent of our families, for test security. So papers that share no question family are not new on their own. What AntiBocor adds, as far as our preliminary search shows, is the workflow after a leak:

- dependency tracking from family to paper, batch, storage site and centre, so every confirmable scope comes with its affected candidates;
- reserves checked for independence from everything exposed before activation;
- replacements from the same compiler, excluding everything exposed, every family on a paper in use and every sealed reserve;
- a refusal, with the shortfall per objective, when nothing safe remains.

We have not run a patent search.

*Sources:* [CBSE Examination Bye-laws, Confidential Works, 47(i)](https://www.cbse.gov.in/cbsenew/Exambylaws_archive/CONFIDENTIAL%20WORKS.pdf); [Times of India, 27 March 2019](https://timesofindia.indiatimes.com/education/news/multiple-papers-qr-codes-live-tracking-how-cbse-plugged-paper-leaks-this-year/articleshow/68588388.cms); [Automated Test Assembly for Large-Scale Standardized Assessments, Psych, 2020](https://www.mdpi.com/2624-8611/2/4/24); [Item exposure and utilization control methods for optimal test assembly, Behaviormetrika, 2023](https://link.springer.com/article/10.1007/s41237-023-00214-1); Assessment Systems' pages on [linear on-the-fly testing](https://assess.com/linear-on-the-fly-testing/) and [Assess.ai test development](https://www.assess.ai/test-development/), opened 4 December 2026; [Using Content Coding and Automatic Item Generation to Improve Test Security, Frontiers in Education, 2022](https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2022.853578/full); [PrairieLearn](https://docs.prairielearn.com/) for randomised question variants.

## The name

**"AntiBocor" means anti-leak, yet you say you don't stop leaks.**

*Bocor* is Malay for leak, and KPM's own statement is titled with *kebocoran soalan*, a question leak (S8 in the facts). The name says what we fight: the damage a leak does to a whole cohort. The product contains and recovers; it does not prevent leaks, and the pitch says so. It works like the watertight compartments of a ship: a breach floods one compartment, not the whole hull.

## Would this have spared the 2026 candidates?

**So with AntiBocor, only the centres supplied from Ipoh would have re-sat?**

We cannot say that. Whether to hold a re-sit is the authority's decision, based on how far the material spread and whether candidates saw it before the paper (F10). What isolation changes is the input to that decision. If every vault holds a different paper with no shared families, photos from one vault carry questions that appear on no other paper, so the re-sit question narrows to the centres that sat that vault's paper. On our synthetic network, a breach of the Selangor vault exposes only the paper its 1,640 candidates sit; with one shared paper, all 3,560 would depend on the exposed content. Local voices have asked for targeted remedial measures if the breach proves contained (F11), and for support for re-sit candidates from rural and interior areas, who may face extra travel costs (F12).

*Evidence:* [Containment](evaluation.md#containment-evalscontainmentpy).

## Leaks found after the sitting

**What if a leak surfaces only after the paper was sat, like Mathematics Paper 2?**

The first complaint about Mathematics arrived on the day the paper was sat (F9). AntiBocor records when evidence was first seen and whether the paper has been sat. After a sitting a reserve cannot help, so the engine reports the recommended re-sit scope: which centres and candidates sat the exposed content, and how many sat unexposed papers. The authority decides on any re-sit; the engine never does. It can compile the re-sit paper with the same exclusions.

*Evidence:* [decisions, Domain](decisions.md#domain) (timing); the post-sitting API flow in [Automated tests](evaluation.md#automated-tests).

## Forensic reliability

**Could the matching blame the wrong centre?**

In 39 synthetic cases, it never pointed to another paper. All 36 with a true answer traced correctly, to the right paper, question or family, including blurred and upside-down photos and Malay paraphrases. All 3 unrelated cases abstained. Stacked fractions remain unreadable to the OCR; no paper in these cases displays one. The cases are machine-rendered and correlated, not real photographs of printed pages, so this is not an accuracy estimate. The results fuse OCR wording, numbers, equations and any decoded code with a BGE-M3 semantic ranking; the paraphrases are found only because of that ranking. A match identifies a copy of a paper, never a person. The screen calls it a lead, the scores are heuristic rather than probabilities, and an examiner confirms the scope.

*Evidence:* [Forensics](evaluation.md#forensics-evalsforensicspy) and [evals/forensics.py](../evals/forensics.py); [Not yet measured](evaluation.md#not-yet-measured).

## Data

**Did you use the leaked papers or any real candidate data?**

No. Every paper, question, centre and candidate count is synthetic, and the questions were written for this demonstration. The 24 seed families are synthetic, and no examiner has reviewed them yet. Earlier notes attribute them to Kiro; the team still needs to verify their precise authorship. The Studio's curriculum source is synthetic too, and says that it is not an official Malaysian curriculum. The incident facts come from KPM's statement and news reports, which are cited in the [facts](facts.md); the [attribution](../ATTRIBUTION.md) lists every data source.

*Evidence:* [Not yet measured](evaluation.md#not-yet-measured); [ATTRIBUTION, Data](../ATTRIBUTION.md#data).

## Codes

**Is your QR code compatible with the LP's matrix codes?**

No, and we make no claim about the LP's codes. Our QR code carries the demonstration paper ID only. Tracing does not depend on the code: a crop with the code cut away still identifies its paper, because each variant's questions differ.

## Scale

**SPM uses many vaults. Does this scale?**

We have demonstrated three storage sites and two reserves, not a national network. The families needed grow with the number of variants, so a national rollout would group storage sites into a manageable number of variants, and the shared-family setting trades isolation against inventory where families run short. We have not measured the compiler or the authoring workload at national scale; that belongs in the pilot.

## Endorsement

**Is KPM or the Examinations Syndicate involved?**

No. Neither has seen, reviewed or endorsed AntiBocor. We use their public statements only to describe the problem, and any adoption would need a pilot and expert review first.

## Next step

**What would you do next?**

Run a pilot with examiners on retired, authorised papers. It would measure authoring workload, printing and packing logistics and item calibration, and test evidence photographed from real printed pages. Access control and audit come before any live use.
