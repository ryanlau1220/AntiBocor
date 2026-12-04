# Submission checklist

Both submissions are required and close at **12:00 noon MYT on 6 December 2026**. The walkthrough with judges runs from 13:00 to 15:00, and the finalists' pitches (three minutes plus three minutes of Q&A) from 15:00 to 16:30 ([handbook](https://docs.google.com/document/d/1iKdtKvoFrPp-v3g_BHJo2OUX6JHjNYobfdNjrZmxyeA/mobilebasic), sections 04 and 05).

**Ready** means a file in this repository or a fixed value satisfies the item. **Open** means the team must supply or decide it.

## Demo Submission

Form: [portfolio.attrax.ai/tamapusc](https://portfolio.attrax.ai/tamapusc). The fields below were read from the form's page code on 4 December 2026; required fields carry an asterisk in the form.

| Field | Required | Satisfied by | Status |
|---|---|---|---|
| Project Name | yes | AntiBocor | Ready |
| Your Name | yes | | Open: team |
| Email | yes | Seen by the organisers only | Open: team |
| WhatsApp | yes | Seen by the organisers only | Open: team |
| Live Demo URL | yes | The form says it "Must be a deployed, publicly reachable link" and "Not a local or editor-preview URL." See [the live demo link](#the-live-demo-link). | Open: decision |
| GitHub Repository | no | `origin` is configured as [ryanlau1220/AntiBocor](https://github.com/ryanlau1220/AntiBocor); verify the submitted commit is pushed and accessible to judges | Open: verify access |
| Team Members | no | | Open: team |
| Session | yes | 12.04-12.06 ATOX × TAMAPUSC Malaysia AI Hackathon 2026 | Ready |
| Cover Image | yes | JPG, PNG or WEBP up to 5 MB, for example a screenshot of Recover after step 4 of the [demo script](demo-script.md), taken on the submitted build | Open: team |
| Description | yes | [Description](#description) below | Ready |
| Consent to showcase and promotion | yes | Before agreeing, check that the submitted materials contain only content the team may share: third-party licences are in [ATTRIBUTION.md](../ATTRIBUTION.md), and news quotations appear only in [facts](facts.md) | Open: team decision |

The Hi3D workshop form at portfolio.attrax.ai/hi3d is a separate, optional submission (handbook section 03); do not use it for AntiBocor.

### The live demo link

AntiBocor has no authentication and is meant to run on localhost ([README](../README.md); HANDOFF section 6 allows a hosted demo only with synthetic fixtures and data that is isolated and reset). The form asks for a public deployment, so the team has to choose one of these:

| Option | What judges get | Cost and risk |
|---|---|---|
| A static page (for example on Vercel or Netlify) with the playable recording, screenshots and the repository link, while the working app runs on the team laptop during the walkthrough | A public link that always works | Judges cannot use the app remotely |
| A hosted synthetic-only instance, reset on a schedule | The working app | A server that can hold both Ollama models in memory (5.2 GB and 1.2 GB on disk) and run them on its CPU; anyone with the link can reset the scenario or upload files |
| A temporary tunnel to the laptop | The working app while the laptop is online | Exposes the unauthenticated API to the internet; the least safe option |

Recommendation: the static page, plus the live app on the laptop during judging. Choose the hosted instance only if the organisers require judges to use the app remotely, and ask about it at the briefing.

## Project & PPT Submission

Form: [Feishu form](https://wcndia7nxaeh.feishu.cn/share/base/form/shrcn2Pf29vzhdVW7FlA7ErT3Zg). It asks for a Feishu sign-in or guest session, so its fields could not be read in advance. The handbook (section 05) lists what to prepare:

| Handbook item | Satisfied by | Status |
|---|---|---|
| Project title | AntiBocor | Ready |
| Team name | | Open: team |
| Final member names | | Open: team |
| A team contact | | Open: team |
| A concise account of the user problem, evidence, solution and AI contribution | [Problem, evidence, solution and AI](#problem-evidence-solution-and-ai) below; [pitch](pitch.md); [facts](facts.md); [README](../README.md); [decisions](decisions.md) | Ready |
| A working prototype or demonstrable creation | This repository ([README](../README.md#start)) and the [demo script](demo-script.md) | Ready locally; verify repository access |
| Presentation slides | Build them from the [pitch](pitch.md), which names each slide | Open: team |
| A playable demo backup | A recording of the [demo script](demo-script.md), steps 1 to 7, on the submitted build | Open: team |
| Sources, models, tools and data used | [ATTRIBUTION.md](../ATTRIBUTION.md) and [facts](facts.md) | Open: verify submitted-build inventory |
| Relevant permissions | [ATTRIBUTION.md, Data](../ATTRIBUTION.md#data): synthetic data only; the DSKP PDF is not redistributed | Ready |
| Prior work and what was developed during the event | [ATTRIBUTION.md, Prior work and event work](../ATTRIBUTION.md#prior-work-and-event-work) | Open: confirm timing and authorship |
| Testing evidence | [Evaluation notes](evaluation.md) and the commands under Verify in the [README](../README.md#verify) | Open: rerun on submitted build |
| Limitations | [Evaluation, Not yet measured](evaluation.md#not-yet-measured), [decisions, Not implemented](decisions.md#not-implemented-or-not-verified) and the [Q&A](qa.md) | Ready |
| The next step you would take | [Pitch](pitch.md) close and [Q&A, Next step](qa.md#next-step) | Ready |

## Before the deadline

| Item | Status |
|---|---|
| Both submissions complete | Open |
| Judges can open every shared link: test each one in a private browser window while signed out | Open |
| Keep slides, a PDF backup of the slides, a prototype or demo link, a playable recording and the source files (handbook section 05) | Open for the slides, their PDF, the link and the recording; Ready for the source files |
| Credit existing work and disclose AI tools and data sources (handbook section 05) | Open: verify the timing and authorship of prior and event work, including the precise contributions of Codex, Kiro and team members; the earlier Git history is unavailable in this checkout. Record the verified account in [ATTRIBUTION.md](../ATTRIBUTION.md) |
| Verify event work and authorship using available records and the commands in [ATTRIBUTION.md](../ATTRIBUTION.md#prior-work-and-event-work). Initial commit `0d712be` is a snapshot authored after the briefing; its timestamp does not establish when its contents were created. | Open |
| The documents match the submitted commit. Earlier notes reference unavailable commit `9941d0a`, so recheck against the actual submitted build. Before committing, `git diff --stat HEAD -- README.md docs/evaluation.md apps/api apps/web` shows local changes; after committing, compare against a verified baseline that exists in this repository. A changed `docs/evaluation.md`: update the numbers in the [pitch](pitch.md) and the [Q&A](qa.md). A changed `pyproject.toml`, `uv.lock`, `package.json` or `pnpm-lock.yaml`, or a changed model list in the README: update ATTRIBUTION.md. Changes under `apps/web/src` or `apps/api/antibocor`: rehearse the [demo script](demo-script.md) and update its labels, counts and fallbacks | Open |
| Keep credentials and personal data out of public demos (handbook section 05) | Ready: synthetic data only, and `.env` is ignored by git |

## Confirm at the briefing (4 December, 13:00 MYT)

- The track: Education, Skills & Employment (HANDOFF section 3).
- The final rubric; the handbook's weights are marked pending final approval.
- Whether a static page is acceptable as the Live Demo URL.
- That the team has 3 to 5 members (handbook section 01).

## Ready-to-paste text

### Description

AntiBocor is a local-first compiler and recovery tool for paper examinations. From one blueprint it compiles a different, independently checked paper for each storage site, so a breached vault exposes only the papers it held. When leaked evidence surfaces, local OCR and matching in Malay and English trace it to the paper that carries it, even with the printed code cut off. An examiner confirms the scope, and the engine activates an independent sealed reserve, compiles a replacement, or refuses when nothing safe remains. A local model drafts new bilingual question families; code verifies them and an examiner approves. All data is synthetic.

### Problem, evidence, solution and AI

**Problem.** On 2 December 2026 the Examinations Syndicate said it had traced leaked SPM 2026 papers, through codes printed on them, to one vault in Ipoh. Eight papers in six subjects were affected, and every candidate registered for an affected paper will re-sit it or sit it later, including 407,225 Mathematics candidates ([facts](facts.md) F1, F3, F4, F6). When every centre sits the same paper, one breach reaches every candidate who sits it.

**Evidence.** KPM's statement and news reports, collected in [facts](facts.md), including public calls for targeted remedial measures instead of automatic re-sits for all candidates (F11), and for support for re-sit candidates from rural and interior areas, who may face extra travel costs (F12).

**Solution.** AntiBocor compiles a different paper for every storage site with no shared question families, traces leaked evidence to the paper that carries it, and recovers only the centres that depend on the exposed content, with a sealed reserve or a replacement from the same compiler. On the synthetic network, a breach of the Selangor vault exposes only the paper its 1,640 candidates sit; with one shared paper, all 3,560 would depend on the exposed content ([evaluation](evaluation.md#containment-evalscontainmentpy)).

**AI contribution.** A local `qwen3:8b` drafts bilingual question families in a typed expression language, grounded in a synthetic curriculum source; in the measured run of the adopted configuration 4 of 8 drafts passed every deterministic gate, and examiners still review each one. Local RapidOCR reads leaked evidence, and matching against every printed question in Malay and English, checked against any decoded code, traces it; a local BGE-M3 model adds a multilingual semantic ranking that finds paraphrases. In 39 synthetic cases, all 36 positives traced to the right paper, question or family, all 3 negatives abstained and none pointed to another paper ([evaluation](evaluation.md#forensics-evalsforensicspy)). Code verifies every result, and humans authorise every decision.
