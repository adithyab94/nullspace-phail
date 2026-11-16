# Null Space: plan for every prize

We aim at all five prizes. Each needs something different, so each step below names the prize it serves.
`journal.md` records what happened; this file records what we intend and why. Update both after each run.

## The prizes and what decides them

| Prize | Credits | Decided by | When | What it rewards |
|---|---|---|---|---|
| Mid-season leader | $2,500 | The 5 best Totals on the stage-1 board; each team's **best** submission re-run with more episodes on unpublished tasks like the stage-1 tasks | 15 Nov, 23:59 UTC | A best stage-1 policy that **generalises**, not one tuned to the 320 board episodes |
| 1st / 2nd / 3rd | $12k / $6k / $3k | The finale on a real Franka + Robotiq, 3 ZED cameras. Finalists: top 10 of a re-run of each **final entry** on unpublished tasks, in both simulators, that beat the best baseline | Close 13 Dec; finale 15–17 Dec | A policy that works on a **real robot** within a time cap, and scores well in MolmoSpaces **and** RoboLab |
| Best open-source write-up | $1,500 | Positronic and Nebius judges: **reproducible** (our code builds the submitted image, and it scores), **clear** (another team can follow it), **useful** (a method, an ablation or a negative result) | Published within 7 days after the close | The method and the evidence, not the score |
| Early bird | $100 | First 50 teams scored by 2 Nov | Done (29 Oct) | — |

Rules that shape the plan:

- **Final entry = the last stage-2 submission that scores before the close**, even if an earlier one scored
  higher. The best image must be the last one sent.
- The best baseline (MolmoAct2, 0.306 now) is re-run with the finalists: we must beat it in the re-run, not
  only on the board.
- The re-runs use unpublished tasks: anything that overfits the 320 board episodes is a liability for the
  mid-season prize and the finale.
- Thinking time counts in simulation and, by nature, on the real robot. Latency work pays twice.
- The finale uses the same image. There is no separate real-robot policy.

## Strategy to the finale (written 10 Nov; it holds until 15 December)

Every slot and every spend serves one aim: the best final entry on 13 Dec, and a policy that works on the real robot
from 15 to 17 Dec. The stage-1 board does not decide money. On 10 Nov five teams have 0.70 or more there, but the
best teams scored about 0.2 on RoboLab and failed on the real robot in the check.

Budget: about $60 of Nebius credit is left for the whole competition. Board submissions cost nothing. Each Nebius
start needs approval, a cost estimate and a self-delete timer (see `nullspace/AGENTS.md`).

| Dates | Slots | Aim | Work |
|---|---|---|---|
| 10–15 Nov | 6 | Measure FLUX 3 Action in MolmoSpaces and make it fast | 10 Nov: `2b7a5b99eb32bd61`. Then lead or RTC on the FLUX server, built on the Mac (free). Then `sd-fp8r` if calls stay slow |
| 16 Nov | 1 | First stage-2 Total | Send the best FLUX image. MolmoBot has 0.248 on RoboLab already, so it needs no slot |
| 17–30 Nov | 14 | Raise the Total | Schedule and camera settings of FLUX, one change for each slot. No router with FLUX: it does not fit (see the organizers' answer). Ask for a real-robot check |
| By 1 Dec | — | Licence decision | No answer, or a no, on FLUX: change to the router with pi0.5, or to MolmoBot |
| 1–10 Dec | 10 | Confirm, do not explore | Rerun the two best candidates to know their spread. Use Nebius money only for one job that a measured gap justifies |
| 11–12 Dec | 2 | Final entry | Send the chosen image on 11 Dec, and again on 12 Dec before 20:00 UTC, so that it is the last scored submission |
| 13–17 Dec | — | Finale | Send nothing. Be ready to answer the organizers |

**The mid-season prize rewards a place in the top 5.** At 23:59 UTC on 15 Nov the organizers take the 5 teams with the
best stage-1 Total. They run each team's best submission again, with more episodes, on unpublished tasks like the
stage-1 tasks. The best Total in that run wins. A place in the top 5 gives a chance at the prize, and a policy that
generalises has an advantage in that run. On 10 Nov 5th place has 0.703 (226 of 320). Our best run has 208.

Rules for the whole period:

- One hypothesis for each slot, written in `journal.md` before the submission.
- A change that wins only on the stage-1 board, and that can hurt RoboLab or the real robot, does not go in.
- On the real robot one episode serves alone and has a cap of 2 minutes. Prefer settings that are fast and safe.
- The write-up (by 20 Dec) uses the same records; keep them complete.

## Stage 2 opens (16 Nov; this section overrides the older sections where they differ)

Facts from the updates page, the rules and the board on 16 Nov:

- Each submission runs in MolmoSpaces and RoboLab. The Total is the mean of the two scores. Up to 12 sessions from
  both simulators share one 24 GB slice. A call that takes more than 15 s fails the submission, and it counts.
- No team has a stage-2 score yet. The best baseline is GR00T N1.7: Total 0.319 (MolmoSpaces 0.225, RoboLab 0.412).
  pi0.5 is 0.306, MolmoAct2 0.286. A finalist must beat the best baseline on new tasks.
- The mid-season prize uses each team's best stage-1 run. We were 10th (0.65), so it is out of reach.
- Real-robot check of the top 10 teams (10 to 13 Nov, 10 tasks x 3 episodes): our MolmoBot run finished 1 of 30 and
  had 5 safety stops. All 10 teams finished 7 of 270. The public FLUX 3 Action finished 6 of 10, with RoboLab 0.755
  on the same 12 tasks (teams: 0.28 to 0.56).
- JPEG: raw frames make a real-robot call 1.2 to 4.6 s slower. The FLUX image already sends JPEG at quality 90.
  The MolmoBot server sends raw frames (`compress_images=False`); a MolmoBot entry must turn JPEG on and measure again.
- RTC: our own RTC run on 11 Nov scored 0.163 because a board call takes 1.1 to 1.6 s. Do not use RTC.
- The client must be 0.47.24 or later. We upgraded it on 16 Nov.

Decision on 16 Nov: the first stage-2 submission is the FLUX v1 image (`sha256:d0f73914…`), unchanged. It measures
the RoboLab score of FP8r. If RoboLab is 0.45 or more, FLUX stays the finale entry. If it is clearly lower,
build MolmoBot with JPEG for the next submission.

## The general policy (written 9 Nov; this section overrides the older sections where they differ)

Goal: one final entry that does well in MolmoSpaces, in RoboLab and on the real robot. The real robot decides
the prizes, so it has the most weight.

### Evidence

| Model | MolmoSpaces | RoboLab | Real robot | GPU memory |
|---|---|---|---|---|
| Null Space (MolmoBot) | 0.650 best, 0.613 mean | 0.248 | 0 of 5 | fits |
| FLUX 3 Action | not measured | 0.554 | 7 of 7 | 33 GB, over the limit |
| Cosmos 3 Nano | not measured | 0.416 | 8 of 8 | 35 GB, over the limit |
| pi0.5 | 0.178 | 0.427 | not in the check | 10 GB |
| GR00T N1.7 | 0.253 | 0.368 | 2 of 8 | 10 GB |
| MolmoAct2 | 0.306 | 0.265 | 7 of 8 | 15 GB |
| Galaxea G0.5 | 0.156 | 0.266 | 6 of 8 | not checked |

- No known model is good on all three. MolmoBot is good only in its own simulator.
- MolmoBot fails fast on the real robot: 16 s to 37 s in 4 of 5 episodes, and it grasped a wrong item.
- MolmoBot has a higher success rate than FLUX 3 Action on only 2 RoboLab task texts. MolmoBot ran each task once,
  and FLUX 3 Action ran each task three times.
- 33 RoboLab task texts have no success from any of the 9 compared policies. Do not plan for those tasks.
- Sampling and timing settings are exhausted: lower flow noise lost, and the fine-tune of the MolmoBot action expert
  lost. More work on MolmoBot alone cannot fix RoboLab or the real robot.

### The organizers' answer on two models (10 Nov)

Sergey wrote on 10 Nov: the rules do not forbid an image with several models that picks one for each episode. He does
not expect it to do well, for three reasons (see https://competition.phail.ai/updates.html#stage-2-one-policy):

- In stage 2, MolmoSpaces and RoboLab episodes run against one container at the same time, up to 12 in any mix, on
  one 24 GB slice.
- The mid-season winner and the finalists are chosen on new tasks. The start pose, the scenes and the camera images
  can differ from the board, so a route that is tuned to the board can choose the wrong model.
- The finale runs on a real robot with the same image. There is no separate policy for the real robot.

What this changes:

- Candidate 2 stops. FLUX 3 Action alone uses 19.5 GB of the 24 GB, so MolmoBot cannot fit beside it.
- Candidate 3 stays allowed, but its route signal must work on new tasks and on the real robot, and it must choose
  the general model when it is not sure. It stays a fallback if FLUX is blocked.
- Candidate 1, one general model, is the main line.

The FLUX licence and the prize money: the organizers allow an entry with FLUX 3 Action, if Black Forest Labs does not
object. Adithya asked Black Forest Labs on 10 Nov; there is no reply yet.

### Candidates, in order

The Total values are estimates from the table. Only a measurement can confirm a value.

1. **FLUX 3 Action alone, on a prequantized variant (`variants/gd-fp8r` first).** Total = about (x + 0.5) / 2. The
   value x is the unmeasured MolmoSpaces score. This is the true single general model. Quantization can lower the
   0.554 and the 7 of 7, so we must measure them again.
2. **Router: MolmoBot in MolmoSpaces, FLUX 3 Action elsewhere.** Total = about 0.58. It needs both models in 24 GB,
   which is doubtful, and it needs the organizers' answer on two models.
3. **Router: MolmoBot in MolmoSpaces, pi0.5 elsewhere.** Total = about 0.52. Both models have open licences and
   probably fit. The real-robot result of pi0.5 is weak (13 of 30 in the table of BFL, not checked by the organizers).
4. **Fine-tune of FLUX 3 Action or pi0.5** on simulator demos from the MolmoBot data, mixed with DROID data. Start
   this only after candidate 1 or 3 gives a measured gap. A fine-tune can damage real-robot skill, and our first
   fine-tune lost. Clause 4b of the FLUX licence needs a check first.

For comparison, the current best teams have about (0.74 + 0.25) / 2 = 0.49 if their RoboLab score did not change.

### Gates, cheapest first

Do a gate only when the earlier gates did not stop the candidate. Each spend or submission needs approval.

| # | Gate | Who | Cost | Stops |
|---|---|---|---|---|
| 1 | Ask the organizers: may an image hold two models? (Answered 10 Nov: yes, but not advised.) May an entry use FLUX 3 Action, given its licence and the prize money? (Yes, if Black Forest Labs does not object. Asked BFL on 10 Nov.) | Adithya | none | Routers, FLUX |
| 2 | Ask hi@phail.ai for a real-robot check of a new image. `docs/evaluation.md` says the first check is free | Adithya | none | none |
| 3 | Accept the BFL terms for both repositories and make a read token | Adithya | none | FLUX |
| 4 | Find a registry that the platform can read but the public cannot. `adibrao/nullspace-policy` is public, and gated weights must not go in a public image | Agent | none | FLUX |
| 5 | Build `droid_3cam` with `variants/gd-fp8r` on a Nebius VM. Measure the peak GPU memory and the call time | Agent | about $5 | FLUX if over about 23 GB |
| 6 | Submit to the stage-1 board with one daily slot. This gives x, the call time under load, and warmup under 30 min | Agent | one slot | Candidate 1 if x is low |
| 7 | On 16 Nov, send the best candidate to stage 2 to get its RoboLab score | Agent | one slot | none |
| 8 | Measure pi0.5 and MolmoBot together in 24 GB, and test a route signal | Agent | about $5 | Candidates 2, 3 |

The call time decides gate 6. BFL reports about 140 ms on an RTX 5090. We have a quarter of an RTX PRO 6000, and up to
12 episodes share it in MolmoSpaces. A chunk of FLUX 3 Action lasts about 2.1 s, so the arm moves for about
2.1 / (12 x call time) of the episode when the server is saturated. A call of 400 ms gives about 44%. Batched
calls are the remedy to test if this is the limit.

**A route signal** must default to the general model when it is not sure. A wrong route on the real robot costs more
than a wrong route in the simulator. Use a route only if the organizers allow it, and say so in the write-up.

### Decision rule on 16 Nov

- FLUX 3 Action fits, the licence is clear, and x >= 0.50: candidate 1 becomes the base of stage 2.
- FLUX 3 Action fits and the licence is clear, x < 0.50, and two models are allowed: candidate 2 if it fits.
- FLUX 3 Action is blocked and two models are allowed: candidate 3.
- All are blocked: keep MolmoBot for the score, and test a fine-tune of pi0.5 as the only general path left.

### What we stop

- No more reruns or settings for the stage-1 score. From 10 Nov each daily slot tests a general candidate.
- The old 0.650 entry stays on the board, because the board keeps the best run. The stage-1 prize is not the aim now.

## What we know (30 Oct)

- Best: `molmobot-v2`, 0.431, 5th. The leader has 0.591, all from pick and pick-and-place.
- **The policy is compute-bound, not skill-bound.** Up to 12 episodes run at once against our one server, which
  answers one call at a time on a quarter of an RTX PRO 6000. In v2 a call waited about 1.0 s and the arm had
  commands for 34% of each failed episode. When saturated, the arm moves for about
  `steps executed per call ÷ (12 × compute per call)` of the time.
- More calls (replan4) or slower calls (flow20) lost a quarter to a half of the score, exactly as that predicts.

## Stage 1 (now → 15 Nov): the mid-season prize

Goal: a top-5 Total by 15 Nov whose **best** submission generalises.

0. **Done 31 Oct:** `h16_flow5_nohist` 0.600, 1st. Dropping the history frames was the gain, not the chunk
   length. The arm moves 74% of the time. Next: lead on top of nohist, `nullspace/NEXT.md`.
   1 Nov: lead6 0.619 (1st), rerun 0.603: noise about ±0.02, settings exhausted. 2 Nov: MolmoBot-Img-DROID
   0.584 against MolmoBot-DROID lead6 mean 0.616 (3 runs): **stay on DROID lead6** (`67042a22…`). From 3 Nov one slot a day, the Mac submits (`HANDOVER.md`).
   **Open/close fine-tune** is the trip's main work: MolmoSpaces has a scripted Franka open generator
   (`FrankaOpenDataGenConfig`) and MolmoBot its trainer. Scope cameras, wording, GPU-hours and cost first. Budget ~$125 Nebius: ≤ $40 stage 1, $85 kept for stage 2; training on Colab units (`HANDOVER.md`).
1. **Throughput** (31 Oct, 5 slots). Execute more of each chunk and compute less per call:
   `droid_h16_flow5`, `droid_h12_flow5`, `droid_h16_flow5_nohist` (images built, see `README.md`).
   Expected: the arm's moving share from 34% to 60–85%.
2. **Batching** (next). Answer the waiting episodes in one batched forward pass instead of one by one. The
   upstream collator takes a list, so the model can batch; the server needs a small batching queue. This is
   the largest gain left, and it is a reusable method for every team (write-up).
3. **Smaller compute per call** if needed: fewer image tokens, a lower resolution, `torch.compile`.
4. Keep every variant's score and its per-episode timing (`tools/episode_stats.py`): the ablation table is
   the core of the write-up.
5. Before 15 Nov, the board's **best** submission is what the mid-season re-run uses: no action needed beyond
   having the best one scored. Prefer settings that are physically sensible over ones that win a few board
   episodes, because the re-run tasks are new.

## Stage 2 (16 Nov → 13 Dec): the finale

Goal: be a finalist, and do well on the real robot.

1. On 16 Nov, run the best stage-1 image in stage 2 at once, to learn its **RoboLab** score. RoboLab is a
   graded score, so partial progress counts; what MolmoBot does there is unknown.
2. Decide what RoboLab needs: a different camera mapping, task wording, or a second model.
3. **Real-robot readiness.** MolmoBot is trained in simulation only. AllenAI reports zero-shot transfer for
   MolmoBot, but the finale has ZED cameras, real lighting and a time cap. Check:
   - the image settings that differ between the sim and ZED cameras (resolution, aspect, exposure);
   - the shoulder detector on real camera views (it was trained on sim frames, so it may need real frames);
   - latency on the real robot, where the server serves one episode, not 12.
   Positronic's phail.ai runs real DROID robots; their earlier sim-to-real test agreed on 13 of 14 policy pairs.
4. **The last scored stage-2 submission before 13 Dec must be the chosen final entry.** Plan the last week:
   no experiments after the final entry is sent, or resend it last.

## Write-up (publish by 20 Dec)

Goal: the clearest reproducible account, with ablations and negative results.

- Licence: the repository is Apache-2.0 (OSI-approved), as is MolmoBot. Before publishing, make the fork public
  (or publish a clean repository) and check every file in it: no keys, no private data.
- **Reproducible**: each image is built from a commit by `docker/Dockerfile.serve-molmobot-droid` or the patch
  recipe, and its digest is in `README.md`. Keep that mapping exact.
- **Clear**: `journal.md` is the draft. Write it for another team.
- **Useful**: the findings other teams can reuse:
  - a sim-trained model on its own simulator beats real-robot models 2× with no training;
  - the left/right shoulder detector, with the per-episode camera order as ground truth;
  - thinking time with 12 concurrent episodes makes the policy compute-bound, and the throughput formula;
  - the ablation table, including the variants that lost (flow20, replan4): negative results count.
- Include the tools: `tools/artifacts.py` downloads a run's episodes, `tools/episode_stats.py` reduces them.

## Every run, without exception

1. One hypothesis, written in `journal.md` before the submission.
2. A commit for the code, a digest for the image, both in `README.md`.
3. After the score: `results/<id>-<tag>/` (result, policy log), `tools/episode_stats.py` on its episodes, the
   score table, and a line on what it showed.
