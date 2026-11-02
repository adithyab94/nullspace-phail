# Null Space: plan for every prize

We aim at all five prizes. Each needs something different, so each step below names the prize it serves.
`journal.md` records what happened; this file records what we intend and why. Update both after each run.

## The prizes and what decides them

| Prize | Credits | Decided by | When | What it rewards |
|---|---|---|---|---|
| Mid-season | $1,500 | The 5 best Totals on the stage-1 board; each team's **best** submission re-run with more episodes on unpublished tasks like the stage-1 tasks | 15 Nov, 23:59 UTC | A best stage-1 policy that **generalises**, not one tuned to the 320 board episodes |
| 1st / 2nd / 3rd | $12k / $6k / $3k | The finale on a real Franka + Robotiq, 3 ZED cameras. Finalists: top 10 of a re-run of each **final entry** on unpublished tasks, in both simulators, that beat the best baseline | Close 13 Dec; finale 15–17 Dec | A policy that works on a **real robot** within a time cap, and scores well in MolmoSpaces **and** RoboLab |
| Best open-source write-up | $1,000 | Positronic and Nebius judges: **reproducible** (our code builds the submitted image, and it scores), **clear** (another team can follow it), **useful** (a method, an ablation or a negative result) | Published within 7 days after the close | The method and the evidence, not the score |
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
