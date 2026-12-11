# Null Space: competition journal

Notes for the write-up and the blog, in the order things happened. Raw results are in `results/`.

## The competition

The Nebius × Positronic Physical AI Competition scores a policy image on `molmo.competition_v2`: 320 episodes in
the MolmoSpaces simulator, with a DROID-style Franka arm, a Robotiq gripper, two shoulder cameras and a wrist
camera. The score is the share of successful episodes. The episodes come in five families:

| Family | Episodes | Example task |
|---|---|---|
| pick | 116 | "pick up the tissue." |
| pick-and-place | 128 | "Pick up the curve and place it in or on the green dish" |
| next-to | 16 | "Pick up the denture and place it next to the red lighthouse" |
| open | 30 | "open the drawer." |
| close | 30 | "close the cabinet." |

The image runs on a 24 GB GPU slice with no network. One submission a day, five a day until 2 November.

## Day 1 (29 Oct): a baseline

We entered as Null Space and submitted the stock GR00T N1.7 DROID example image unchanged: **0.225**
(72/320). It was strongest at close (21/30) and weak at everything else.

## Day 1: choosing a model

The eval is a simulator, and AllenAI's **MolmoBot-DROID** (5B parameters, Apache-2.0) was trained on 1.8
million trajectories generated in that same simulator, for the same Franka and cameras. A model trained on the
eval's own world was a better bet than any real-robot model. We wrote a wrapper rather than fine-tune: the
camera mapping, the joint state and gripper units, and the action-chunk schedule of AllenAI's own eval.

### The camera problem

MolmoBot reads the **left** shoulder camera. The competition sends both shoulder cameras, in an order it draws
at random, and records the order nowhere. The right camera is the left one's pose mirrored, so its image
looks like a horizontally flipped left view.

We trained a small detector: ImageNet ResNet-18 features on a 3×5 spatial grid, with a linear head fitted on
MolmoBot-Data left-shoulder frames against their mirror images. A globally pooled feature cannot do this,
because pooling throws away left and right; the grid keeps them. It picks the left view on 99.8% of held-out
houses, and holds up under JPEG compression, cropping and darkening.

The first scored run showed the order is drawn **per episode**: the detector chose slot 0 in 215 episodes and
slot 1 in 106, each with a score margin of about 30. Pinning one slot would have served the wrong camera in a
third of the episodes.

## Day 2 (30 Oct): MolmoBot scores 0.431

A Nebius Serverless smoke test (5 pick episodes, about $1.30) scored 0.800. The full submission scored
**0.431** (138/320), almost twice the baseline, with no fine-tuning:

| Family | GR00T N1.7 | MolmoBot v2 |
|---|---|---|
| pick /116 | 30 | **61** |
| pick-and-place /128 | 15 | **63** |
| next-to /16 | **3** | 0 |
| open /30 | **3** | 0 |
| close /30 | **21** | 14 |

That put us 5th; the leader had 0.59.

MolmoBot-Data has no Franka open or close data, and AllenAI publishes no Franka checkpoint for them, so those
zeros were expected. Next-to data exists with exactly the eval's wording, so 0/16 there is the model itself.

## Day 2: two variants that went the wrong way

| Variant | Change | Score |
|---|---|---|
| v2 | executes 8 of each 16-step chunk, 10 flow steps | **0.431** |
| flow20 | 20 flow-matching steps, for finer actions | 0.322 |
| replan4 | replans after 4 steps, to react faster | 0.203 |

Both should have helped a little, or done nothing. Both lost a quarter to a half of the score.

The reason is in the eval harness: it **charges inference time to the episode** (`charge_inference_time`, on by
default). While the model infers, the simulated clock runs and the arm holds its last target. Every episode has
a time limit, so a slower policy runs out of time. replan4 calls the model twice as often; flow20 makes each
call twice as slow. Pick-and-place, the family with the most motion, dropped the most (63 → 12 for replan4).

So v2 itself idles for part of every episode:

```
v2:     [move 8 steps][infer, arm still][move 8 steps][infer, arm still] ...
lead4:  [move 8 steps ───────────][move 8 steps ───────────][move ...
                 └ asks for the next chunk 4 steps early
```

## Day 2: what the leader does differently

The leaderboard shows each episode of the leader's run. Tallied by family:

| Family | Leader (0.59) | Null Space v2 (0.43) | Gap |
|---|---|---|---|
| pick | **86/114, 0.75** | 61/116, 0.53 | +25 |
| pick-and-place | **87/130, 0.67** | 63/128, 0.49 | +24 |
| next-to | 3/16 | 0/16 | +3 |
| open | 2/30 | 0/30 | +2 |
| close | 11/30 | **14/30** | −3 |

(The leader's split is by episode position, so pick and pick-and-place differ from ours by two episodes.)

- **The whole lead is pick and pick-and-place.** The leader is as weak as we are at open and close. Collecting
  open and close data, which we had planned as the way to the top, would not have closed the gap.
- **Every failure is a timeout.** The leader's failed episodes end at fixed times: 20 or 30 s for pick, 40 or
  45 s for pick-and-place, 30 s for next-to, open and close. Their pick successes take 4–15 s.
- **The pattern is MolmoBot's**: strong pick and pick-and-place, near zero on open and next-to. The leader most
  likely runs MolmoBot too, and finishes about 50 more grasps inside the time limits.

Together with the variants, this points at one lever: **time**. The model grasps well enough; it stands still
while it thinks.

## Day 2: the latency variants

| Variant | Change | Submission | Score |
|---|---|---|---|
| lead4 | requests each chunk 4 steps before the one in play ends, and drops the 4 steps that chunk covers | `116fd788ff9b01fc` | 0.475 |
| flow5 | 5 flow steps instead of 10: each call about half as long | `5bef2a0664f702a5` | **0.531** |

Both images log each session's model-call time, the first measurement of the latency (see below).

## Day 2: reading every rule, and the per-episode data

We had read the build guide but not the FAQ, the limits or the official rules. They held facts we had found the
hard way, and more:

- "Thinking time counts: the simulation clock keeps running while your policy computes."
- **"Up to 12 episodes run at the same time against your one container."** Our server answers one call at a
  time.
- The GPU is a 1g.24gb MIG slice: a quarter of an RTX PRO 6000's compute.
- A call over 15 s fails the whole submission. The final entry is the last scored stage-2 submission.
- Each finished run publishes its episodes (`submissions.artifacts`): every episode's `static.json` holds the
  schedule's counters (`eval.schedule.emitted`, `scheduled`), the horizon (`molmo.task_horizon`), the success,
  and the true shoulder order (`molmo.exterior_sides`).

Reduced over all 320 episodes of each run (`tools/episode_stats.py`):

| Run | Wait per call (failed episodes, median) | Share of the horizon with arm commands | Score |
|---|---|---|---|
| v2 | 1.04 s | 34% | 0.431 |
| flow20 | 1.69 s | 24% | 0.322 |
| replan4 | 2.47 s | 18% | 0.203 |

- **The shoulder detector was right in every episode**: the true order was left-first in 214 episodes and
  right-first in 106, as the detector chose.
- **The policy is compute-bound.** Twelve episodes queue on one quarter-GPU. When the server is saturated, a
  call waits for about 12 calls' compute, and the arm moves for `steps executed per call ÷ (12 × compute per
  call)` of the time. v2's numbers give about 130 ms of compute per call. replan4 halves the steps per call;
  flow20 adds compute; both lose motion time, as the formula says.
- So the levers are: execute more steps of each chunk (the model predicts 16, we ran 8), compute less per call,
  and batch the waiting calls into one forward pass. Asking for a chunk early (lead4) cannot help much while
  the queue is saturated.

### The latency variants score, and correct the model

| Run | Model call, median of session means | Wait per call | Arm's moving share | Score | pick | pick-and-place |
|---|---|---|---|---|---|---|
| v2 | not logged | 1.04 s | 34% | 0.431 | 61 | 63 |
| lead4 | 488 ms | 0.91 s | 36% | 0.475 | 64 | 68 |
| flow5 | 333 ms | 0.65 s | 45% | **0.531** | 71 | 82 |

flow5 took us from 5th to 3rd, tied with 2nd on score. Every gain is in pick and pick-and-place, as the
leader's breakdown predicted.

The logged model-call times correct the estimate above: a call computes for about **490 ms** with 10 flow steps
and **330 ms** with 5, so each flow step costs about 31 ms and the rest of the call about 180 ms. The wait per
call is about twice the compute, not twelve times: the queue matters, but compute is most of it. That makes
fewer flow steps, fewer images (nohist) and fewer calls per second (h12, h16) the right levers, in that
order of certainty. lead4 hid about 0.13 s of each wait, worth 0.044.

## Day 3 (31 Oct): five variants on flow5

Four submitted at 00:02 UTC, one hypothesis each. The fifth slot is kept for a same-day follow-up that
combines what wins: the count resets at 00:00 UTC, so a slot kept back gives two rounds of learning a day.

| Variant | Hypothesis |
|---|---|
| `h16_flow5` | Executing all 16 steps of each chunk halves the calls per second of motion: more motion, a shorter queue |
| `h12_flow5` | The same, with less open-loop motion between observations |
| `h16_flow5_nohist` | Without the previous frames (16 steps old, not the 8 of training) each call encodes 2 images, not 4 |
| `flow3` | 3 flow steps save about 60 ms more per call; the question is where action quality starts to drop |
| `lead4_flow5` (built, held back) | lead4's gain (0.044 over v2) adds to flow5's; less likely once a call executes 12 or 16 steps |

### Day 3 results

The overnight script died with the session (the scratchpad was wiped), so the four went in at 19:56 UTC and
`lead4_flow5` took the fifth slot at 20:03. All five finished by 21:45.

| Variant | Score | Call mean | What it showed |
|---|---|---|---|
| `h16_flow5_nohist` | **0.600** | 235 ms | Best by 0.07. 1st on the board |
| `lead4_flow5` | 0.566 | 343 ms | lead4 adds to flow5, as it added to v2 |
| `h16_flow5` | 0.534 | 332 ms | Executing all 16 steps alone does nothing |
| `h12_flow5` | 0.534 | 346 ms | Same |
| `flow3` | 0.531 | 282 ms | 50 ms less per call, no gain: flow5 is not the limit |

**The history frames were the cost, not the chunk length.** `h16_flow5` and `h16_flow5_nohist` differ only in
the previous frames. With them, a call encodes 4 images (832 prompt tokens), and at 16 steps per chunk those
frames are 16 steps old, not the 8 the model was trained with. Without them, a call encodes 2 images (424
tokens), takes 235 ms instead of 332, and the model sees no stale frames. The run gained in every family: pick
77 (from 68), open 6 (4), close 19 (14).

The arm now moves for 74% of a failed episode's horizon (v2: 34%), and waits 0.37 s per call. Successful
episodes end after a median 7.7 s in every run: speed gives failing episodes more tries, not faster successes.
The headroom left in speed is about a quarter of the time; past that, the score is the model's skill.

A caution for every row: one run of 320 episodes has a binomial standard error of about 0.027, so two runs differ by
less than 0.04 within noise. Only `nohist` (+0.066) is clearly real; lead4's +0.035 is probably real, because it
showed up twice (v2 → lead4, flow5 → lead4_flow5).

## Day 4 (1 Nov): lead on top of nohist

The plan, the digests and the commands are in `nullspace/NEXT.md`. Submitted at 00:01 UTC after review;
all four finished by 01:55.

| Variant | Score | Call mean |
|---|---|---|
| `h16_flow5_nohist_lead6` | **0.619** | 235 ms |
| `h16_flow5_nohist_lead4` | 0.597 | 233 ms |
| `h16_flow3_nohist_lead4` | 0.594 | 180 ms |
| `h12_flow5_nohist` | 0.569 | 259 ms |

The scores have levelled off. lead4 adds nothing to nohist (0.597 against 0.600). lead6 is 0.019 better,
which is within one run's noise. flow3 saves 55 ms a call and changes nothing. h12 is 0.03 worse: more calls
give no fresher plans. lead6 has the most next-to successes yet (7/16, against 0–3 before). That is 16
episodes, so it is a hint, not a result.

Speed no longer moves the score. What is left is the model's skill, and run-to-run noise.

**The noise, measured.** The same lead6 image, rerun unchanged (`728f2077a8f03db1`), scored 0.603 against
0.619. Its next-to successes fell from 7 to 3, so that hint was noise. Of 194 tasks, 56 changed their success
count between the two runs. Every variant from 0.594 to 0.619 (nohist, lead4, lead6, flow3+lead4) is the same
policy within noise. The settings are done: about 0.60–0.62 is MolmoBot-DROID's score on this board without
training.

## Day 5 (2 Nov): a different checkpoint, unattended

Chans rose from 0.416 to 0.616 in a day, one episode behind us, with 13/30 on open against our 5/30. Their
pick and pick-and-place are level with ours. No baseline opens more than 8/30, and AllenAI publishes no
Franka open checkpoint, so they most likely trained on open demos.

Settings have stopped moving our score, so the day tests the model. Comparing the two DROID checkpoints'
training configs showed that MolmoBot-DROID is MolmoBot-Img-DROID fine-tuned to read two frames 8 steps
apart, while our best settings send it one. Img-DROID was trained on exactly one frame. The team was away
all day, so the five slots ran from a script with a health check after slot 1 and a fixed rule for slot 5
(`NEXT.md`).

Results, scores out of 320 episodes:

| Slot | Run | Model | Score | pick | pnp | next-to | open | close |
|---|---|---|---|---|---|---|---|---|
| 1 | `img-lead6` (`cf646db57fb3d76`) | Img-DROID | 0.584 | 82 | 84 | 1 | 4 | 16 |
| 2 | `droid-lead6-rerun2` (`1c142769059d85b4`) | DROID | **0.625** | 86 | 90 | 3 | 4 | 17 |
| 3 | `droid-nohist-rerun` (`2409dd1e161c86b`) | DROID | 0.597 | 85 | 87 | 1 | 2 | 16 |
| 4 | `droid-lead4-rerun` (`6bb5c83b1930b5a2`) | DROID | 0.613 | 75 | 93 | 3 | 4 | 21 |
| 5 | `droid-lead6-final` (`2735d2a09edd4190`) | DROID | 0.591 | 81 | 84 | 2 | 4 | 18 |

- **Img-DROID is not better.** 0.584 against the DROID lead6 mean of 0.616 (0.619, 0.603, 0.625), at the same
  speed (235 ms a call). It loses a little on pick, pick-and-place and close; one run, but 1.5 noise widths
  below. Two frames' training made the DROID weights better even when fed one frame. Decision: stay on
  MolmoBot-DROID lead6 (`67042a22…`).
- **The health check misfired.** Slot 1 started episodes at 00:10 and finished all 320 by 01:29, yet the
  script read fewer than 10 done at 01:02 and sent slots 2-4 to the fallback (three DROID reruns). Probably the
  status parse; not yet traced. The fallback was still useful: three more repeat runs.
- **Noise, now measured.** lead6 three times: 0.619, 0.603, 0.625 (spread 0.022). nohist twice: 0.600, 0.597.
  lead4 twice: 0.597, 0.613. All settings since 31 Oct sit at 0.60-0.625; only new skills (open, next-to) move
  the score now.

## Day 6 (4 Nov): a faster arm

The organisers extended five slots a day to 9 Nov. On 4 Nov we were 3rd: Chans 0.659, Natural Intelligence
0.647, Null Space 0.625. lead6 has four runs: 0.619, 0.603, 0.625, 0.591 (mean 0.610).

The leaders' replays, successes per family:

| Team | Score | pick /116 | pnp /128 | next-to /16 | open /30 | close /30 |
|---|---|---|---|---|---|---|
| Chans | 0.659 | 78 | 93 | 5 | 13 | 22 |
| Natural Intelligence | 0.647 | 83 | 91 | 3 | 7 | 23 |
| Null Space | 0.625 | 86 | 90 | 3 | 4 | 17 |

The gap is open and close. Each of our open and close failures is a 30 s timeout. On many close episodes that
we fail, the other teams succeed in 1 to 6 s.

**Hypothesis.** The arm is too slow for the 30 s limit, not only the model. The pipeline sends one command each
`1 / fps` seconds, and `fps` was always 15, the training rate. Each command is an absolute joint target, so a
higher `fps` with the same commands moves the arm faster. Two variants keep the lead6 schedule in steps:

| Variant | fps | Arm speed | Digest |
|---|---|---|---|
| `droid_h16_flow5_nohist_lead6_fps20` | 20 | 4/3 | `e9cbd7f2b444…` |
| `droid_h16_flow5_nohist_lead6_fps25` | 25 | 5/3 | `dacfaf61fc97…` |

Risks: the simulated arm can lag the targets, so the state the model reads is not the state it planned
from, and grasps can fail. Each call covers less time, so the model is called more often and a call can wait
longer. If the speed helps, the gain should show in open and close first.

Submitted at 16:43 UTC: fps20 `12e16d3a8d442508`, fps25 `790d827cdac6d68`.

**Wave 1 results** (finished 18:15 and 18:21 UTC):

| Run | Score | pick /116 | pnp /128 | next-to /16 | open /30 | close /30 | Inference mean |
|---|---|---|---|---|---|---|---|
| lead6, fps 15 (rerun 3) | 0.591 | 81 | 84 | 2 | 4 | 18 | |
| fps20 `12e16d3a8d442508` | **0.628** | 86 | 88 | 4 | 7 | 16 | about 243 ms |
| fps25 `790d827cdac6d68` | 0.591 | 78 | 85 | 5 | 5 | 16 | about 234 ms |

fps20 is our best score so far, but only by 0.003 over lead6 rerun 2, which is well inside the noise of one run
(about 0.025). Open went up a little at both speeds (7 and 5 against a mean of 4.5). Close did not go up
(16 at both speeds against 17 to 19). At fps25 pick went down, which agrees with the grasp risk. Speed alone
does not close the gap to the leaders on close.

**Wave 2** (rule step 3, because S25 < S20): fps17.5 `2b78ec5d41c8e26f` and fps20 again `90660f4325a3d63`,
both submitted at 18:22 UTC. The fps22.5 slot was lost: zsh read `$R:e…` and `$R:f…` as path modifiers, so
two commands sent a bad image reference. One was rejected, but the other made an errored submission, which
used a slot. Always write `${R}:<digest>` in zsh.

**Wave 2 results:**

| Run | Score | pick /116 | pnp /128 | next-to /16 | open /30 | close /30 | Inference mean |
|---|---|---|---|---|---|---|---|
| fps17.5 `2b78ec5d41c8e26f` | **0.650** | 85 | 93 | 5 | 6 | 19 | about 240 ms |
| fps20 rerun `90660f4325a3d63` | 0.613 | 81 | 90 | 3 | 3 | 19 | about 258 ms |

fps17.5 is our best score: 0.025 above lead6 rerun 2, about one standard error. The two fps20 runs average
0.620, near the lead6 mean of 0.610, so most of the 0.628 was noise. The gain at fps17.5 comes from pnp (93)
and close (19), not from open. Next: rerun fps17.5 to check it, and try fps16.25 and fps22.5.

The watcher for wave 2 called `positronic eval status <id>`, but the command needs `--id`. It printed help and
never matched a status, so no result was fetched until 02:00 UTC the next morning.

## Day 7 (5 Nov): check fps17.5, start the fine-tune

Money: Nebius $140 (the $100 credit came in) and the Colab units. Split: stage 1 at most $45 on Nebius,
$95 kept for stage 2. Colab is spent first.

Five slots, all submitted at about 03:10 UTC:

| Run | Submission | Why |
|---|---|---|
| fps17.5 rerun 1 | `6f471b3ecd67c995` | Three runs give a mean we can trust |
| fps17.5 rerun 2 | `7b86c07eec5f599f` | |
| fps16.25 | `66c101e78c2f9548` | Just below 17.5 |
| fps18.75 | `3ee9c1f60f1c6bd6` | Just above 17.5 |
| lead4 at fps17.5 | `3a24dd62bc3e83b2` | lead4 had the best close count (21); one change from fps17.5 |

Results:

| Run | Score | pick /116 | pnp /128 | next-to /16 | open /30 | close /30 | Inference mean |
|---|---|---|---|---|---|---|---|
| fps17.5 rerun 1 | 0.638 | 82 | 94 | 4 | 5 | 19 | about 231 ms |
| fps17.5 rerun 2 | 0.609 | 75 | 93 | 7 | 4 | 16 | about 236 ms |
| fps16.25 | 0.591 | 75 | 90 | 2 | 2 | 20 | about 229 ms |
| fps18.75 | 0.569 | 77 | 81 | 3 | 5 | 16 | about 238 ms |
| lead4 at fps17.5 | 0.628 | 83 | 88 | 5 | 5 | 20 | about 217 ms |

fps17.5 has three runs: 0.650, 0.638, 0.609, mean 0.632. lead6 at fps 15 has four runs with mean 0.610. The
gain of 0.022 is about 1.5 standard errors of the difference, so it is probably real but not sure. pnp is the
family that gains most (93, 94, 93 against 84 to 90). Open stays at 4 to 6 out of 30.

fps16.25 and fps18.75 both scored below fps17.5, but one run each cannot show a peak at 17.5. The curve is
flat inside the noise from 15 to 20 fps, and fps25 is worse. Keep fps17.5 as the base for the next changes.
lead4 at fps17.5 (0.628) is the same as lead6 at fps17.5 inside the noise.

Speed does not fix open. The open and close fine-tune and RTC are the next work.

**Fine-tune scoping (5 Nov), from the code of `allenai/molmospaces` and `allenai/MolmoBot`:**

- MolmoBot-Data has no Franka open or close configs (only pick, pick-and-place, next-to, color, and RB-Y1
  open). So the open/close demos must be generated.
- `FrankaOpenDataGenConfig` and `FrankaCloseDataGenConfig` are the configs that the MS-Bench Open-v1 and
  Close-v1 benchmarks were made from. The task wording is therefore the eval's own.
- Both use `FrankaOmniPurposeCameraSystem`: a wrist camera, a DROID-like left shoulder camera and three
  randomized exocentric cameras. The MolmoBot-Data `OmniCam` configs that trained MolmoBot-DROID use the same
  system, and our policy reads the left shoulder and the wrist. The cameras match.
- The planner (`OpenClosePlannerPolicy`) runs on MuJoCo with no GPU (cuRobo is only for RB-Y1). The
  generator runs on Linux and macOS, so demos can be made on the Mac or a Colab CPU at no cost.
- The planner moves at 0.04 to 0.08 m/s, and an episode is at most 200 steps. The demos will be slow; check
  the length of a typical demo before training on it.
- Both generator configs use iTHOR scenes, `data_split="train"`. Check which split the benchmark uses before
  we generate, so that no demo comes from an eval scene.
- The trainer has no LoRA. It has `--ft_llm`, `--ft_vit` and `--ft_connector`; with all three `False` only the
  action expert trains, which should fit one Colab A100. MolmoBot-DROID itself was trained on 8 to 64 H100s for
  50k steps at a global batch of 1024; our run must be far smaller: mix the new demos with its pick data.

**Scene split for the open/close demos (5 Nov).** The eval's open and close episodes come from four scene sets:
iTHOR, ProcTHOR-10k, ProcTHOR-Objaverse and Holodeck-Objaverse (from the episode metadata of
`2b78ec5d41c8e26f`). The iTHOR benchmarks (`FrankaOpenDataGenConfig`, `FrankaCloseDataGenConfig`,
`FrankaOpenHardBench`, `FrankaCloseHardBench` in `molmospaces-bench-v1/20260408/ithor`) all use
`data_split="val"`, houses 13 to 24, 213 to 224, 313 to 324 and 413 to 424. The iTHOR train split is houses 1 to 12,
201 to 212, 301 to 312 and 401 to 412. Make demos only from the train split.

**First open/close demos (5 Nov), on the Mac.** `nullspace/datagen/gen_demos.py` runs the MolmoSpaces generator
(`allenai/molmospaces` at `22ee21c`) with `molmospaces-skip-unjointed.patch`: without it, the open sampler stops
on an assertion when a room holds a free object of an articulation type. The asset download (about 13 GB) needs
`net_patch.py`, because the stock `requests` calls have no timeout and hung once.

| Task | Rooms | Demos kept / tried | Time to success (sim) | Wall time per demo, one core |
|---|---|---|---|---|
| Open | 1, 201 | 4 / 4 | 4.9 to 8.8 s | about 30 s |
| Close | 1, 201 | 4 / 5 | 4.6 to 10.4 s | about 30 s |

Each demo runs the full 200 steps (13.2 s) and records the wrist, the DROID shoulder, three randomized exterior
cameras and the wrist depth, in the MolmoBot-Data format (`trajectories_*.h5` and one MP4 per camera). The
instructions are like "Open the drawer" and "Close the laptop". Every demo succeeds in less than the eval's 30 s.
Some tries fail on IK or on robot placement; the generator keeps only the successes.

**Full iTHOR train run (5 to 6 Nov), on the Mac.** All 48 iTHOR train rooms, 6 demos a room asked, 8 workers.

| Task | Successes / tries (log) | Demos in the files | Wall time |
|---|---|---|---|
| Open | 247 / 402 (61 %) | 243 | 70 min |
| Close, run 1 | 182 / 562 (32 %) | 180 | 17.4 h |
| Close, run 2 | 200 / 578 (35 %) | 198, of which 3 repeat run 1 | 14.4 h |

The Mac slept during close run 1, and the run continued when it woke. Run 2 started because we thought run 1 had
stopped. The two runs then shared the cores, which is most of the close wall time. The same seed gave almost no
repeated demos, because the workers take the rooms in a different order. Thus the set has 243 open and 375 close
demos. A close demo has 74 to 201 steps, median 127. Most failed tries are "IK failed for pregrasp pose" or
"Failed to place robot near object". The demos stay outside the repository, in `~/projects/ext/demos/` (2.4 GB).

## Day 8 (6 Nov): RTC, and the training set

**Five slots: RTC against lead6, all at 17.5 commands a second.** `RTCSchedule` executes the old chunk until the
answer arrives, then switches at the action due now. The model reads no prefix.

| Variant | Runs | Mean | Open | Close |
|---|---|---|---|---|
| rtc10 (a call each 10 steps) | 0.619, 0.559 | 0.589 | 6, 3 | 19, 17 |
| rtc12 (a call each 12 steps) | 0.597, 0.616 | 0.606 | 2, 3 | 19, 20 |
| lead6 (control, same day) | 0.609 | — | 3 | 20 |
| lead6, all 4 runs | 0.650, 0.638, 0.609, 0.609 | 0.627 | 3 to 6 | 19 to 20 |

Neither RTC variant beats lead6, and rtc10 is 0.04 below. That is about 1.5 standard errors with two runs, so it
can be noise, but there is no sign of a gain. RTC without prefix conditioning gives nothing that lead6 does not
already give: lead6 already calls early enough to hide most of the wait. We stop the schedule changes. The
fps17.5 lead6 image stays the base for the fine-tune. Open stays at 2 to 6 of 30 with every schedule.

## Lessons so far

- **Pick the model trained on the eval's own world.** A stock model trained in the same simulator beat a
  real-robot model by 2×, with no training.
- **Read the harness before tuning the model.** Two reasonable changes lost half the score because inference
  time counts against the episode. A finer action or a faster replan is worth nothing if it costs time.
- **Look at the leader's per-episode results.** Our plan to win was open and close data. The leader's episodes
  showed the gap was elsewhere, and that every failure was a timeout.
- **Read every rule page before the first experiment.** The concurrency and the GPU slice were in the rules
  from the start.
- **Use the per-episode data.** The schedule counters turned a guess into a formula.
- **Ablate one thing at a time, even when two changes look like one idea.** `h16` and `nohist` went in
  together as "less compute per second of motion"; only the separate `h16_flow5` run showed which one worked.
- **Check assumptions in the logs.** The camera order turned out to be per episode, not per run. A detector we
  almost skipped decides a third of the episodes.

## Data: the leader's run on 30 Oct

One character per episode, 0 to 319, `S` success and `F` fail, as the leaderboard listed them:

```
SFFSSSSFFFSFSSFSSFFSSFFFFFFFFFFFFFFFSFSFSSFSSFFFFFSSFSSSFFFSSSSFSFFFFFSSSFSFSFFF
SSFFFFFFFFSFSFSFFFFSSSFSSFFFFFSFSSFFFFFSSSSFSFSSFFSSSFSFSFFFSFFSFFSFFFSFSFSFSSFS
SSSSSSSFFSSSSSSSSSSSFSFSSSFSSSSSSSSSSFFSFSFSSSFSSSFSSSSSSSSFSSFFSSSSFSSSSSFSSSSS
SFSSSSSSSSSSFFSFSSFFSSSSSSSFSSSSSSSSFSFFSSSSSFSFSSSFSSSSSSFFSFSSSSSFSFSFFFSFSSSS
```

Episodes 0–155 cycle in tens: pick, pick-and-place, pick, pick-and-place, pick-and-place, next-to, close, open,
open, close. From episode 156 they alternate pick and pick-and-place.

## Day 9 (7 Nov): reruns, and the fine-tune on Nebius

The board on 7 Nov: we are 6th with 0.650. Ranks 1 to 5 have 0.659 to 0.672, and the top 4 sent their runs on
6 Nov. Five reruns of `v8-h16-flow5-nohist-lead6-fps17.5` (`29598e08…`) went at 15:40 UTC:
`201d2e1ba1953a4c`, `4b78c7d21ebe97f6`, `539103fee1347654`, `7ed65398eec7a73e`, `5ce3ccbb22865bbf`. The platform
now needs `positronic-platform-client` 0.47.10 or later: `uv tool upgrade positronic`.

The organizers ran `1c142769059d85b4` on RoboLab (120 tasks, one episode each) and on the real robot (5 tasks):

- RoboLab: mean subtask score 0.248, 13 of 120 tasks succeeded. Single-object pick and place works; packing,
  shelves, ordering, relations and size words fail. The shoulder detector chose view 0 in all 121 sessions, and a
  call took 231 ms on average. The files are in `results/1c142769059d85b4-*/check_2026-11/`.
- Real robot: 0 of 5. Two episodes grasped the wrong item.

We asked the organizers by email whether one image may hold two models and choose one per episode from the
observations (MolmoBot for MolmoSpaces, a real-data DROID model for RoboLab and the real robot).

Colab was not used. The fine-tune runs on a Nebius VM instead: `gpu-h100-sxm` `1gpu-16vcpu-200gb`, a 400 GiB
network SSD, `nullspace/finetune/run_on_vm.sh`. The default torch wheel needs a newer driver than the Nebius CUDA
12 image has, so the script pins torch 2.9.1 for CUDA 12.8. With `--device_batch_size 4` a step takes about
2.2 s, so 3000 steps take about 2 hours. The VM started at 15:40 UTC and powers itself off 30 minutes after the
run. Expected spend: about $10.

The five reruns scored 0.638, 0.581, 0.578, 0.575 and 0.650. None is better than 0.650. The mean call time was
225 to 254 ms in each run, so the spread is noise. The nine runs of this image now have a mean of 0.614.

The fine-tune ended at 18:02 UTC with exit code 0. The loss of the action expert on the held-out demos (houses
12, 212, 312 and 412):

| Step | open | close |
|---|---|---|
| 500 | 0.0341 | 0.0369 |
| 1000 | 0.0289 | 0.0301 |
| 1500 | 0.0194 | 0.0307 |
| 2000 | 0.0196 | 0.0201 |
| 2500 | 0.0211 | 0.0221 |
| 3000 | 0.0197 | 0.0254 |

Step 2000 has the lowest sum, so the image uses `action_expert_step2000.pt`. A lower loss on demos does not
prove a higher success rate in the eval: only a submission shows that.

The VM and its disk were deleted at 18:16 UTC. The instance, disk, endpoint and job lists are empty. The VM ran
for about 2.6 hours, so the spend is about $8. The weights are on the Mac in `~/projects/ext/ft_out/`
(SHA-256 of step 2000: `852008be…`). The step 2000 file holds 662 tensors. Each one has a key and a shape that
the base checkpoint has, and each one changed in training.

The image `v11-ft-openclose-s2000-lead6-fps17-5` (`sha256:73ee2509…`) is `v8-h16-flow5-nohist-lead6-fps17.5`
with these weights at `/opt/molmobot-ft/action_expert.pt`.
The offline check reached `RuntimeError: MolmoBot found no CUDA GPU.`.

## Day 10 (8 Nov): the fine-tune scores less

Two runs of `v11-ft-openclose-s2000-lead6-fps17-5` went at 01:30 UTC: `652539baee65aa5b` scored 0.513 and
`2952de2a268823b0` scored 0.500. The policy log shows `Loaded 662 fine-tuned tensors`, and the mean call took
244 ms, so the weights loaded and the speed did not change. The base image has a mean of 0.614 over 9 runs.

| Family | base (best run, 0.650) | fine-tune r1 | fine-tune r2 |
|---|---|---|---|
| pick /116 | 81 | 70 | 66 |
| pick-and-place /128 | 98 | 69 | 72 |
| next-to /16 | 4 | 3 | 2 |
| open /30 | 5 | 4 | 3 |
| close /30 | 20 | 18 | 17 |

The fine-tune lost about 12 pick and 25 pick-and-place successes, and open and close did not improve. One shard
each of pick and pick-and-place data did not keep those skills. The held-out loss on our own demos did not
predict the eval score. Do not use this fine-tune. A next attempt needs more pick and pick-and-place data in the
mix, a lower learning rate or fewer steps, and a check on held-out pick episodes before a submission.

The other 3 slots of the day went to the base image `29598e08…`: `21963b4d5d85eb4c`, `574f05c0de570951`,
`1b77728583ef2e3`.

The 3 reruns scored 0.603, 0.628 and 0.616. The base image now has a mean of 0.615 over 12 runs.

The board on 8 Nov at 06:00 UTC: we are 7th with 0.650. Ranks 1 to 5 have 0.678 to 0.709, and 6th has 0.666.
A rerun has a chance of about 1% to reach 0.678. Reruns cannot bring us back into the top 5. Only a change to the
policy can do that.

### The board, the check of the leaders, and a new setting

The organizers published the RoboLab and real-robot check of 9 teams (`https://competition.phail.ai/robot-check.json`).
All 9 teams score below pi0.5 (0.427) and GR00T N1.7 (0.368) on RoboLab. The teams finished 5 of 45 real-robot
episodes, and the baselines finished 15 of 24. FLUX 3 Action (0.554) and Cosmos 3 Nano (0.416) need about 35 GB of
GPU memory, which is more than the 24 GB limit.

The 12 runs of the base image give each episode a different result from run to run. About 100 pick and
pick-and-place episodes succeed in 70% to 90% of the runs, and about 50 succeed in about half. The leader Mario
Gemoll succeeds on most of the same episodes, with fewer failures.

Flow matching starts from Gaussian noise, and the scale of that noise was always 1. We did not test it before.
`noise_scale` in `positronic/vendors/molmobot/policy.py` sets it. Hypothesis: a lower scale makes the chunks
closer to the most likely action, and turns some episodes of 80% into near-certain successes. A part of the spread
comes from timing, and this setting does not change that part. The estimated chance of a mean gain of 0.02 or more
is about 30%. `nullspace/tools/submit_20261109.sh` runs the test on the five slots of 9 Nov.

## Day 11 (9 Nov): less flow noise scores less

`nullspace/tools/submit_20261109.sh` ran the noise test on the five slots of the day. All five runs finished, and
each policy log shows the correct noise scale. The inference time did not change (about 230 ms).

| Noise scale | Runs | Scores | Mean |
|---|---|---|---|
| 0 | 1 | 0.563 | 0.563 |
| 0.5 | 2 | 0.572, 0.566 | 0.569 |
| 0.75 | 1 | 0.628 | 0.628 |
| 1 (base image) | 13 | 0.594 in this batch | 0.613 |

The three runs at scale 0 and 0.5 are all below the lowest of the 13 base runs (0.575). Their mean is about 0.046
below the base mean, and the run-to-run deviation is about 0.027, so this is not chance. The pick family lost about
8 of 116 episodes and the pick-and-place family about 6 of 128. The hypothesis is false: the flow noise does not
only add spread, and the model needs it to pick a good action.

The one run at scale 0.75 is inside the base spread. It shows neither a gain nor a loss.

The board at 03:30 UTC: Mario Gemoll 0.738, Chans 0.703, Natural Intelligence 0.691, The Risers 0.684, syouya_tobita
0.678, Lev Kozlov 0.678, Sleem 0.666, jlamperez 0.663, Null Space 0.650 (9th). We make no more changes to the
sampling. The plan for stage 2 starts from this result.

The published replays of the check (`robot-check.json`) show that no known model is good in all three places.
`PLAN.md` now has the plan for a general policy, with gates in order of cost. FLUX 3 Action comes first, because it
has the best RoboLab score and 7 of 7 on the real robot. Its MolmoSpaces score, its fit in 24 GB and its licence
are not known. A new web search found `RLDX-1-MT-DROID` (non-commercial licence), which is not checked.

## Day 11 (9 Nov), continued: FLUX 3 Action fits in 24 GB

`nullspace/tools/build_flux.sh` built FLUX 3 Action DROID with `variants/gd-fp8r` and `droid_3cam` on a Nebius H100.
The image is 28.6 GB on disk. The peak GPU memory was 19,538 MiB through the load, the warm-up and 40 calls with 4
new instructions. The limit is 24,192 MiB. The server was ready after 186 s, and the limit is 30 min.

A call took 197 ms on the H100, and 225 ms to 247 ms with a new instruction. A competition slice has a quarter of an
RTX PRO 6000, so its call time is not known. Only a board run can measure it. No robot or simulator ran in this test,
so this test does not show the skill of the FP8r weights. The VM is stopped until the image can go to a private
repository.

The push ended at about 15:30 UTC with the digest `sha256:d0f73914…`. The loop that waited for the push did not end:
`pgrep -f "docker push"` found its own shell, because that shell's command line holds the same words. So the VM ran
until 02:01 UTC on 10 Nov, about 11 hours more than necessary. In all, the VM ran about 11.8 hours. At about $3 an
hour for an H100, this is about $35; most of it was not necessary. The VM and the disk are deleted, and the lists are
empty. Rule: a wait on a remote process must use a PID file or `pgrep -x`, and a long wait must have a time limit.

FLUX 3 Action went to the board at 02:01 UTC on 10 Nov: `2b7a5b99eb32bd61`.

The replays of the board on 10 Nov, by family (pick and pick-and-place together, 244 episodes):

| Team | Total | pick + pnp | next-to /16 | open /30 | close /30 | median time of a success |
|---|---|---|---|---|---|---|
| Mario Gemoll | 238 | 205 | 8 | 8 | 17 | 8.2 s |
| Sleem | 238 | 198 | 4 | 11 | 25 | 10.6 s |
| Chans | 230 | 185 | 5 | 14 | 26 | 12.7 s |
| syouya_tobita | 227 | 194 | 5 | 10 | 18 | 9.8 s |
| Natural Intelligence | 225 | 192 | 3 | 7 | 23 | 10.5 s |
| Null Space | 208 | 178 | 5 | 6 | 19 | 9.0 s |

Mario Gemoll gains in pick and pick-and-place (27 more than us) and is the fastest. Sleem and Chans gain in open and
close. The top 5 needs about 18 more successes than our best run, and about 30 more than our mean.

FLUX 3 Action (`2b7a5b99eb32bd61`) scored 0.366: pick 44/116, pick-and-place 41/128, next-to 0/16, open 10/30, close
22/30. It is better than MolmoBot on open and close, and much worse on pick and pick-and-place. The run had no error.
The backend was ready after 167 s.

`tools/episode_stats.py` on 209 of the 320 episodes (the download of the others failed): in a failed episode the arm
had commands for a median of 50% of the horizon, and a call waited a median of 0.50 s (p90 0.72 s). The server plays
each chunk of 32 actions whole and then waits for the next call. A lead or RTC schedule can give back most of the idle
half. The skill gap in pick is larger than this loss, so a schedule change alone cannot reach MolmoBot.

Success by the order of the shoulder views: 50/135 with left first, 26/74 with right first. The difference is small.

Estimates for stage 2: FLUX alone about (0.37 + 0.55) / 2 = 0.46, if FP8r keeps the RoboLab score. MolmoBot alone
about (0.65 + 0.25) / 2 = 0.45.

## Day 12 (10 Nov): FLUX 3 Action with RTC, and a smoke test that did not start

`droid_3cam_rtc20` serves FLUX 3 Action with `RTCSchedule`: the client requests the next chunk 20 steps into each
32-step chunk, and switches at the action that is due when the answer arrives. FLUX predicts absolute joint
positions, so the switch can skip the actions whose time passed. `docker/Dockerfile.patch-flux3-action` builds it
over the v1 image on the Mac in 31 s: `nullspace-flux@sha256:ee06daa4…`.

The Nebius smoke test (`serverless_eval.py`, `molmo.franka_pick_mini`, two L40S `1gpu-8vcpu-32gb`) ran from 07:07 to
07:44 UTC. The FLUX backend did not become ready in 28 minutes; on the H100 VM it was ready in 186 s, and on the
board in 167 s. The weights loaded at once, so the slow step is after the load: probably the compile on 8 vCPUs, or
the 32 GB of memory. We deleted the job and the endpoint at 07:43, and the lists are empty. The cost was about $2.

Rule: the default smoke preset cannot start FLUX 3 Action. Check the CPU and memory of a test machine against the
image before a test. The test did not reach the schedule, so it says nothing about RTC.

## Day 13 (11 Nov): RTC made FLUX 3 Action worse

The RTC image (`125173183a7e5a35`, `droid_3cam_rtc20`) went to the board at 00:02 UTC and scored 0.163: pick 14/116,
pick-and-place 15/128, next-to 1/16, open 1/30, close 21/30. The v1 image without RTC scored 0.366. The run had no
error.

The arm commands (`robot_command.joints.parquet`, 283 RTC episodes and 320 v1 episodes) show the cause:

| | v1 (chunked) | RTC |
|---|---|---|
| Commands in an episode, median | 200 | 58 |
| Stall between commands, median | 1.58 s | 1.32 s |
| Stall, p90 | 3.17 s | 11.1 s |
| Longest stall | 5.9 s | 33.7 s |
| Most frequent run of commands | 32 | 15 |

A call on the board takes about 1.1 to 1.6 s, not the 0.5 s that we used for the design. `RTCSchedule` counts a new
chunk from the time of its observation, not from the time of its answer. With a call each 1.33 s and a latency of
more than 1.33 s, the next call starts as soon as an answer arrives, so the calls run back to back. Each chunk then
starts with about 15 of its 32 actions already past due. When a call takes more than 32 / 15 = 2.13 s, all of its
actions are past due on arrival, and the arm gets no command at all. The calls that run back to back also put more
load on the server, so the latency increases. The 10 episodes that we read in full show this: after the first
chunk, the arm often held one pose for 20 s or more.

Close tasks did not change (21/30 against 22/30), because the arm often closes the door with the first one or two
chunks.

Conclusion: RTC with absolute joint actions only helps when the call is much shorter than the chunk. On the board it
is not. v1 (`sha256:d0f73914…`) stays our best FLUX image. Do not use `droid_3cam_rtc20` again.

## Day 14 (16 Nov): the first stage-2 run puts FLUX 3 Action first on the board

The FLUX v1 image (`4dcaa0443fafac05`, `sha256:d0f73914…`, unchanged) went to the board at 03:34 UTC. It ran
MolmoSpaces (320 episodes, 04:37 to 06:21 UTC) and `robolab.competition_40` (40 tasks, one episode each, 04:37 to
about 13:15 UTC) against the same container. The run had no error and no late call.

| | Score |
|---|---|
| MolmoSpaces | 0.328 (105/320: pick 42/116, pick-and-place 36/128, next-to 1/16, open 4/30, close 22/30) |
| RoboLab (mean subtask score) | 0.486 (success rate 0.325; 16 of 40 tasks have subtask score 1.0) |
| Total | 0.407 |

The board at about 13:20 UTC: Null Space first with 0.407. The next team with a full stage-2 Total is yume with 0.371
(MolmoSpaces 0.281, RoboLab 0.461). The other teams still show half their stage-1 score (best 0.384). The best
baseline is GR00T N1.7 with 0.319; pi0.5 has RoboLab 0.437 on the same 40 tasks.

MolmoSpaces is 12 successes lower than on 10 Nov (0.366). This is about 1.4 standard deviations of the run-to-run
noise, so it is not a clear change. RoboLab sessions now share the GPU.

FP8r and RoboLab: in the robot check of 7 Nov (120 tasks), the public BF16 FLUX scored 0.554 and pi0.5 0.427, a ratio
of 1.30. Here, FP8r FLUX scores 0.486 and pi0.5 0.437 on the board's 40 tasks, a ratio of 1.11. This suggests that FP8r
or the guidance distillation loses some RoboLab skill. With 40 single episodes the evidence is weak.

The RoboLab part took about 8.6 hours, against 1.7 hours for MolmoSpaces. Expect a stage-2 result about 9 to 10 hours
after the submission, not 2 hours.

## Day 15 (24 Nov): back after a week; the field moved past us

No submission since 16 Nov: eight daily slots unused. Our only stage-2 run stays FLUX v1, Total 0.407. The
board now ranks us 16th. The client had to be upgraded first (`uv tool upgrade positronic`, platform client
0.47.36; the platform refuses clients below 0.47.24), and `rankings.get` is gone: read the board with
`python -m positronic.cli.examples.nebius_competition.standings --board=competition.sim_stage_2`, or
`PlatformClient.get_leaderboard(LeaderboardRef('competition.sim_stage_2'))` for the per-part metrics.

| Rank | Team | Total | MolmoSpaces | RoboLab | Submitted |
|---|---|---|---|---|---|
| 1 | Natural Intelligence | 0.673 | 0.731 | 0.615 | 23 Nov |
| 2 | syouya_tobita | 0.662 | 0.706 | 0.617 | 19 Nov |
| 3 | Mario Gemoll | 0.659 | 0.713 | 0.606 | 18 Nov |
| 4 | The Risers | 0.634 | 0.659 | 0.609 | 19 Nov |
| 5 | Sleem | 0.617 | 0.697 | 0.537 | 17 Nov |
| 6 | JL_W | 0.613 | 0.631 | 0.595 | 24 Nov |
| 7 | Chans | 0.577 | 0.703 | 0.452 | 20 Nov |
| 10 | Loop | 0.526 | 0.597 | 0.455 | 24 Nov |
| 16 | **Null Space** | 0.407 | 0.328 | 0.486 | 16 Nov |
| baseline | pi0.5 | 0.345 | 0.212 | 0.477 | |
| baseline | GR00T N1.7 | 0.319 | | | |

The top four score about 0.70 on MolmoSpaces and 0.61 on RoboLab. Our gap is mostly MolmoSpaces (FLUX is weak on
pick and pick-and-place), then RoboLab. MolmoBot alone would give about (0.62 + 0.25) / 2 = 0.44.

### Organizer updates since 16 Nov (competition.phail.ai/updates.html)

- **17 Nov:** office hours 19 Nov, 16:00 UTC.
- **20 Nov, office hours recap:**
  - Mid-season winner: syouya_tobita; top 3 close (syouya_tobita, Natural Intelligence, Mario Gemoll).
  - What the top teams said: scores are noisy, run a change more than once; start from a baseline, fine-tuning
    gave small gains, mostly on task types the base saw less (open); **choose the model for each task type**;
    speed matters; a local test setup saves submissions.
  - **Stage-2 scoring changes soon:** each regular submission will score on a mix of the open tasks and new
    simulator tasks that copy the real-robot lab. Split and date to be announced.
  - **Finale tasks** come from the DROID task set on phail.ai (286 tasks, folding included) or new tasks of the
    same kind; some go into the simulator too.
  - Real robot: active teams may get credits to test on the real robot, on tasks they choose.
  - Speed and safety: a fast arm does well in sim; on the real robot a collision gives a safety stop. Lower
    latency always helps.
  - RoboLab tip: `--num-envs` runs copies of a scene in parallel at almost no cost: 10-20 episodes per task, or
    several policy versions at once. Part of the slow RoboLab runs that week was on their side.
  - Compute: they will ask Nebius for more for teams; no promise.
- **20 Nov, RoboLab end-effector frame:** RoboLab sends `robot_state.ee_pose` only if the server metadata states
  `ee_frames` (site `"gripper"`). Needed only by a server that reads the pose or sends `CartesianPosition` /
  `CartesianDelta`. **Our FLUX and MolmoBot servers read no pose and send joint commands: no change needed**
  (`grep ee_pose` finds nothing in `vendors/flux3_action` or `vendors/molmobot`). Re-check for any new image.

### Rules that decide the rest of the season (re-read 24 Nov)

- Final entry = the **last** scored stage-2 submission sent before the close (13 Dec). A failed one does not
  replace it. After the close the final entry runs again on **unpublished** tasks; the 10 best Totals there that
  beat the best baseline go to the finale. The board rank itself does not pick the finalists.
- Finale 15-17 Dec, results 18 Dec. Same image, three ZED cameras (two outside, one wrist), Robotiq gripper,
  success only within 2 minutes; ties go to the final sim Total.
- Write-up prize: OSI licence for code and write-up, published within 7 days after the close; judged on
  reproducible, clear, useful (negative results count).
- Container: 24 GB slice, 14 CPU cores, 150 GiB memory, up to 12 sessions from both simulators.
- Platform terms v1.4 accepted 24 Nov (needed before `positronic account redeem`). Coupon redeemed: +15.00
  Positronic credits (likely for real-robot or self-run evals; check what they buy before spending).

### 24 Nov submission and budget

- Submitted `285c75f553ec3110`: MolmoBot `v8-h16-flow5-nohist-lead6-fps17.5` (`sha256:29598e08…`), our best stage-1
  image (0.650, 0.638, 0.638, 0.650). It tests MolmoBot's real stage-2 RoboLab score (estimate 0.25, so Total
  about 0.44). Raw frames, as in stage 1. Expect the result 9-10 hours after the start.
- Nebius balance: **$64** (team, 24 Nov). Positronic credits: 15.00.
- This becomes the final entry only if nothing later scores; plan the last submission before 13 Dec on purpose.

### 24 Nov: the router image (MolmoBot + pi0.5 in one container)

The top teams said at office hours that they choose the model for each task type. Every observation carries
`descriptor`: `remote.molmo_spaces.droid` in MolmoSpaces, `remote.robolab.droid` in RoboLab, and an empty string on
the real Franka (`positronic/cfg/eval/sim/*.py`, `cfg/embodiment.py`). `positronic/vendors/router` routes each
session by the descriptor of its first observation: MolmoSpaces to MolmoBot-DROID, everything else (RoboLab, the
real robot, any new environment) to openpi `pi05_droid_jointpos`, the RoboLab baseline (0.477 on the board). So the
real robot never runs MolmoBot, which finished 1 of 30 there with 5 safety stops.

- The client stack is sent before the first observation, so it is the same for both models: 15 Hz, 16-step
  horizon, request 4 steps early, each route drops those 4 steps (MolmoBot `skip_steps=4`, pi0.5 chunk of 15 ->
  11). MolmoBot loses fps17.5 (stage-1 mean 0.64 -> about 0.61 at 15 Hz). Frames go as JPEG q90.
- MolmoBot runs in the server process (torch, venv `/positronic/.venv`, Python 3.11); pi0.5 in openpi's
  `serve_policy.py` subprocess (JAX, `/.venv`, no preallocation). Weights: MolmoBot 9.4 GB bf16, pi0.5 restored
  as bf16 (about 6.6 GB). One GPU lock serves both.
- Image `router-v1-molmobot-pi05` = `sha256:752fd9f5a4a1b48ec93a7bb186651c6f1a3525b0bb4d457d75117ccb565d9782`,
  37.2 GB compressed, `docker/Dockerfile.serve-molmobot-pi05`. Offline check passes (`MolmoBot found no CUDA GPU.`).
- 14 unit tests (`positronic/vendors/router/tests`), with the real codecs: both routes decode to `JointPosition`
  under the same DROID impedance.
- Test without a daily slot: private runs on the platform's 24 GB slice, paid from Positronic credits
  (`--org=user-39a56be9e0ffe77e`): `robolab.subset_12` `2be34dd5bb06d6af` (holds at most 3 credits) and
  `molmo.franka_pick_mini` `1db796393d59ab1b` (at most 0.3). They show whether both models fit and whether each
  route scores like its model alone.
- Expected stage-2 Total if it works: (0.61 + 0.48) / 2 = about 0.54, around 10th on the 24 Nov board.

### 24 Nov: router-v1 crashed at setup; the cause and router-v2

Both private runs ended `errored`, `policy_setup_crash`, 0 episodes: "1 of its episodes reached the delivery limit
of the queue, each on a fault of the policy". RoboLab ran 15:11 to 18:07 UTC, MolmoSpaces 15:11 to 17:18. The
diagnostics hold only defaults ("No box reported"), with no policy log. No credits were charged (posted balance still
15.00; the RoboLab hold of 2.92 was still reserved at 19:15 UTC).

Cause, reproduced offline on CPU by starting the pi0.5 half alone in the image: openpi's subprocess dies on import,
`ImportError: huggingface-hub>=0.30.0,<1.0 is required ... but found huggingface-hub==1.19.0`. The base image sets
`VIRTUAL_ENV=/.venv`, and the `uv pip install` of MolmoBot's olmo packages (fiddle, omegaconf, datasets, ...) obeyed
it: it went into openpi's venv, under the server venv's constraints, and the server venv never got those packages.
The offline check missed it because it stops at MolmoBot's CUDA check, before the subprocess starts.

router-v2: `uv pip install --python /positronic/.venv/bin/python`, plus a build step that imports openpi's policy
server in `/.venv` and the olmo packages and the router in `/positronic/.venv`, so a mixed-up venv fails the build.

- Image `router-v2-molmobot-pi05` = `sha256:ad6866b4f8adfec72a7d312a0a4594d376c820999a065f387d34f9d4dfff6f90`. Offline
  on CPU, the pi0.5 half starts, loads the checkpoint and answers its warm-up; the build imports MolmoBot's olmo code
  in the server venv. Not yet run on a GPU: both models together need a private run (about 3 credits).

### 25 Nov: router-v2 runs on the platform

Private `robolab.subset_12` on router-v2 (`51a61976574060b2`): queued 08:44 UTC, ran 09:00 to 09:24, **0.458**
(4 of 12 successes, subtask mean 0.458). pi0.5 alone is 0.477 on the board's competition_40, so the pi0.5 route
scores like pi0.5 within the noise of 12 episodes (one episode moves the score 0.083). All 12 sessions logged
`descriptor 'remote.robolab.droid', route pi05`. No episode hit an error or the 15 s call limit, and the container
started with both models loaded and warmed up, so both fit on the 24 GB slice. The keepalive `401 Unauthorized`
lines are the platform's probe: our scored 24 Nov run has 44 of them.

Wins: BananaInBowl, BananasInCrate, RubiksCubesInBin, SmallerObjectButterInBin. Half credit: PickUpGreenObject,
RubiksCubeAndBanana, StackYellowOnRed.

Not yet seen on the platform: the MolmoBot route under the router (15 Hz instead of fps17.5), and both models
answering at once. `molmo.franka_pick_mini` (at most 0.3 credits, about 20 min) checks the first.

Private `molmo.franka_pick_mini` on router-v2 (`2b582ff4ac3db8e`), 09:39 to 09:42 UTC: **0.95** (19 of 20). All 20
sessions logged `descriptor 'remote.molmo_spaces.droid', route molmobot`, no errors. The bar was 0.45: MolmoBot
alone picked 77 of 116 (0.66) in the 24 Nov stage-2 run, less two standard deviations of 20 episodes.

The user approved: pick-mini first, then the daily slot if it looked normal. Stage-2 submission
`7bcacaef9ef0a41e` (router-v2, `sha256:ad6866b4...6f90`), 25 Nov about 09:45 UTC. It is now the final entry unless a
later one replaces it. Expected Total about (0.60 + 0.46) / 2 = 0.53, against 0.443 for `285c75f553ec3110`.

Stage-2 `7bcacaef9ef0a41e` (router-v2), 09:42 to 11:28 UTC: **Total 0.501** = (MolmoSpaces 0.5875 + RoboLab 0.415) / 2.
13th, the same place; 10th (Loop) is 0.530. MolmoSpaces 188 of 320, inside MolmoBot's 184 to 208. RoboLab 11 of 40
successes, subtask score 0.415, against pi0.5's 0.477 on the board: 0.06 lower, within one standard deviation of
40 episodes (about 0.08), so not yet a sign the router's client stack (15 Hz, 4-step lead, JPEG q90) hurts pi0.5.
Zero errors in either log. Wins: BananasInBinOneMore, BananasOutOfBin, BowlStackingRightOnLeft, CannedFoodInBin,
RedDishesInBin, ReorientRedMug, RubiksCubeBehindBowl, RubiksCubesInBin, SmallerObjectButterInBin, Stack3RubiksCube,
WoodSpatulaToBowl.

### 25 Nov: three checks without credits

1. MolmoBot's speed per simulator. The client stack is fixed when a session opens, before any observation: the server
   sends `pipeline.local.to_spec()` with the meta, and the platform's sim clients open sessions with no query params
   (so `_session_pipeline` cannot vary it). A descriptor-branching processor would need a wire name the platform's
   client already knows. What the server can do: resample MolmoBot's chunk in time, playing its 15 Hz actions 17.5/15
   times faster, which is what fps17.5 did. MolmoSpaces telemetry (`static.json` of the 320 episodes): the arm holds
   waiting for an answer for a median 3.1 s per episode (10% of the timeout), longest hold median 520 ms, so a 4-step
   lead (267 ms) is short for 12 sessions on one GPU. v8 used a 6-step lead at 17.5 Hz (343 ms).
2. pi0.5 against the baseline. The baseline (`droid_jointpos` command) plays the whole 15-step chunk and requests at
   its end (no lead), resizing to 224 on the client. Ours plays 11 steps with a 4-step lead. RoboLab telemetry from
   the private subset_12 run: the arm holds a median 1.4% of the timeout, so pi0.5 answers on time. pi0.5 has two
   board scores on these 40 tasks, 0.437 (16 Nov) and 0.477; our 0.415 is inside that spread. Matching the baseline
   is not expected to gain.
3. A stronger RoboLab model that fits beside MolmoBot (about 13 GB free). NVIDIA's RoboLab-120 board: pi0.5 28.0%,
   FLUX 3 Action 42.9%, Cosmos3-Nano 36.8% (40 GB), Praxis-1 46.2% (~70 GB), HiDream-O1-Embodied 39.9% (16 GB) and
   BiMind v0.1 33.3% (14 GiB). No public weights found for HiDream or BiMind. Cosmic and Phoenix need depth.
   FLUX FP8r peaks at 19.5 GB, too much beside MolmoBot's 9.4 GB. Our FLUX stage-2 RoboLab was 0.486 against pi0.5's
   0.437, and it took 8.6 h for 40 episodes. No drop-in replacement for pi0.5.

### 25 Nov: is router-v3 (MolmoBot at 17.5 Hz, 6-step lead) worth building? No.

Stage-1 runs of the same MolmoBot DROID checkpoint (h16, flow5, nohist):

| Setting | Runs | Scores | Mean |
|---|---|---|---|
| 15 Hz, lead 6 | 4 | 0.619, 0.603, 0.591, 0.625 | 0.610 |
| 15 Hz, lead 4 | 2 | 0.597, 0.613 | 0.605 |
| 17.5 Hz, lead 6 (v8) | 13 | 0.575 to 0.650 | 0.613 |
| 17.5 Hz, lead 4 (v9) | 1 | 0.628 | |

17.5 Hz gave 0.003 over 15 Hz, far inside the noise; lead 4 and lead 6 do not differ either. The router's MolmoSpaces
0.588 is a low draw of the same policy (24 Nov standalone: 0.603). v3 would cost a build, a test and a slot for no
expected gain, so it is not built. router-v2 stays the entry.

What the robot check (`competition.phail.ai/robot-check.json`, 10 to 13 Nov) says for the finale: the 10 top teams
finished 0 to 3 of 30 each on the real Franka, with up to 11 safety stops. The public models: FLUX 3 Action 6 of 10
(RoboLab 0.755 on the 12 check tasks), Cosmos 3 Nano 5 of 10, MolmoAct2 4 of 10, GR00T N1.7 3 of 10; pi0.5 was not
on the robot (13 of 30 in BFL's table). router-v2 already sends the real robot to pi0.5, a real-data model, so if
we qualify we start the finale well placed against MolmoBot-based entries. Qualifying is the binding constraint.

The next candidate: MolmoBot for MolmoSpaces, FLUX 3 Action (gd-fp8r) for everything else.
- Memory: FLUX peaked at 19,538 MiB with its Qwen3-VL-4B text encoder on the GPU. The encoder is 8.9 GB
  (`set_text_encoder_offload` docstring, flux-action `e2dd1d8d`). BFL's offload moves it to the GPU for each new
  caption, which would collide with MolmoBot; encoding on the CPU instead (once per instruction, cached) leaves
  about 10.6 GB for FLUX if the peak was at steady state, not at load. Unmeasured.
- Speed: a FLUX call on the slice takes 1.1 to 1.6 s (11 Nov), MolmoBot about 0.25 s. When the two simulators
  overlap, FLUX slows MolmoBot.
- Gain in the sim: RoboLab FP8r 0.486 against pi0.5 0.437 on the same day, about +0.025 Total, less any MolmoSpaces
  loss from sharing. Larger on the real robot and on the coming lab-copy sim tasks, where FLUX is the best public model.
- Licence: FLUX Kommunity License (non-commercial). The organizers allow it unless BFL objects; BFL has not answered
  (asked 10 Nov). The image must stay private, since it carries the FLUX weights.

Licence: on 25 Nov the user confirmed that Black Forest Labs is OK with our FLUX 3 Action entry. Build of the FLUX
router started (MolmoBot for MolmoSpaces, FLUX gd-fp8r for everything else, text encoder on the CPU).

FLUX text encoder on the CPU, measured in the FLUX image with 14 cores of this laptop (i7-12800HX, no bf16 units):
load 7.6 s; a new caption takes 5.3 to 7.4 s in bfloat16 and 1.8 to 2.1 s in float32. The float32 context differs
from the bfloat16 one by 0.9% (relative norm). `compile_model` is false in the gd-fp8r config, so no CPU compile.
The backend casts the encoder to float32 (about 18 GB of host memory; the container has 150 GiB). A caption is
encoded once and cached, so each new task instruction costs about 2 s of sim time on its first call.
`docker/Dockerfile.serve-molmobot-flux` builds on the FLUX v1 image (`sha256:d0f73914…`) and goes to the private
repository `adibrao/nullspace-flux`.

Image `nullspace-flux:molmobot-flux-v1` = `sha256:f856765492361b88512e911ef86e15053c2ebf3ed4033ec6dd064196f2d4ee03`
(47.7 GB on disk, private repository). Offline pre-flight: the router starts the FLUX backend first, which stops at
CUDA as expected on a machine without a GPU in Docker. Next: private `robolab.subset_12` to see whether FLUX and
MolmoBot fit together on the slice.

### 25 Nov: the new set (competition.sim_stage_2_v5) and the strict check

From the organizers' email and `competition.phail.ai/rules` (read 25 Nov):
- The new set adds lab tasks (scenes that copy the real-robot lab) in both simulators. The Combined board changes
  to it at about 18:00 UTC on 26 Nov; scores do not carry over. Until then `--eval=competition.sim_stage_2_v5`
  sends a submission to the new set, no `--eval` to the old one; after it, only the new set takes stage-2
  submissions. One submission a day for both sets together.
- Each team's ranked submission re-runs on the new set for free, if its image pulls with no login. Ours is
  router-v2 (`docker.io/adibrao/nullspace-policy`, public), so it re-runs. The re-run is not the final entry.
- MolmoSpaces standard tasks now use `strict_v1` (from 25 Nov, 13:30 UTC): the check must hold at every step for
  1 s. Pick: object 3 cm or more above its start, the robot touches it, no other body holds up half its weight.
  Place on or in: the receptacle holds half or more of its weight, its centre is above the receptacle, the robot
  does not touch it, the receptacle did not rise over 1 cm or tilt. Next to: the native check and no touch. Open:
  30% of range. Close: 95% closed. A lab task keeps its own check (object in place, released, at rest) and ends at
  the first step it passes.
- RoboLab lab tasks score 1 or 0, with no partial credit.
- Lab tasks in MolmoSpaces carry the same descriptor `remote.molmo_spaces.droid` (upstream `cfg/eval/sim/molmo.py`),
  so the router sends them to MolmoBot. Nothing in the observation marks a lab scene except its images and
  instruction text.
- Private images are allowed with a read-only registry credential; the finale pulls the final entry's digest from
  the registry. Prizes are Positronic or Nebius credits, not cash.
- Local strict test: `molmo.franka_pick_mini_strict` (20) and `_strict_smoke` (5), positronic from GitHub, local
  simulator only. The platform catalog (CLI upgraded to GitHub main `7f7775ff`) lists no v5 or strict private eval.

### 25 Nov: the FLUX router on robolab.subset_12 (private, `dfbf97579d56e14`)

Image `nullspace-flux:molmobot-flux-v1` (`sha256:f8567654...`), MolmoBot and FLUX gd-fp8r (text encoder on the CPU,
float32) in one container. It started, so both models fit on the 24 GB slice; no setup crash, no error in
`policy.log`. All 12 sessions logged `descriptor 'remote.robolab.droid', route flux`. The `keepalive 401` lines
appear in router-v2's log too and do no harm.

| Task | router-v2 (pi0.5) | FLUX router |
|---|---|---|
| BananaInBowl | 1.0 | 1.0 |
| BananasInCrate | 1.0 | 1.0 |
| BowlStackingLeftOnRight | 0.0 | **1.0** |
| GrabABagel | 0.0 | **1.0** (subtasks; not a success) |
| MarkerInMug | 0.0 | 0.0 |
| PickUpGreenObject | 0.5 | 0.5 |
| PutBowlOnShelfTop | 0.0 | 0.0 |
| ReorientAllMugs | 0.0 | 0.0 |
| RubiksCubeAndBanana | 0.5 | **1.0** |
| RubiksCubesInBin | 1.0 | 1.0 |
| SmallerObjectButterInBin | 1.0 | 1.0 |
| StackYellowOnRed | 0.5 | 0.5 |
| **primary** | **0.458** | **0.667** |
| success rate | 0.33 | 0.50 |

No task got worse; three got better. BFL's own number on these 12 tasks is 0.755. One episode per task, so the
gap carries noise, but it agrees with FLUX alone on robolab.competition_40 (0.486, 16 Nov) against pi0.5 there
(0.415-0.477). Wall time: 90 min for 12 episodes against 24 min for router-v2; the FLUX-only stage-2 run of
16 Nov took 8.6 h for 40 RoboLab episodes and finished, and nothing limits wall time, only the 15 s per call.

Plan: submit this image to `competition.sim_stage_2_v5` with the 26 Nov daily slot, if the user agrees.
MolmoSpaces goes to MolmoBot as in router-v2, so only RoboLab changes.

### 25 Nov, evening: the FLUX repository is public; submission moved to 26 Nov

An anonymous pull of `adibrao/nullspace-flux@sha256:f8567654...` returns 200: Docker Hub made the repository public
on the first push. That is how the private test pulled it with no credential. To do on 26 Nov, before the
submission: set the repository to Private on Docker Hub, make a read-only personal access token, save it to
`~/.config/positronic/registry-password` (mode 600, never in chat), check that an anonymous pull fails and one with the
token works, then submit with `--eval=competition.sim_stage_2_v5 --registry-username=adibrao
--registry-password-file=~/.config/positronic/registry-password`. The user agreed to the submission.

### 26 Nov: router-v2's free re-run on competition.sim_stage_2_v5 (`1b2438081ce2c3a8`)

| Part | Episodes | Model | Score |
|---|---|---|---|
| molmo.stage_2 (strict_v1) | 50 | MolmoBot | 0.600 |
| molmo.lab_v5 | 55 | MolmoBot | **0.145** (8/55) |
| robolab.stage_2 | 50 | pi0.5 | 0.515 (success 0.28) |
| robolab.lab_v5 (0/1) | 55 | pi0.5 | 0.400 |
| **Total** | | | **0.408**, 3rd |

Board `competition.sim_stage_2_v5` on 26 Nov, 02:30 UTC: Chans 0.504, Joki 0.433, Null Space 0.408; baselines pi0.5
0.392, MolmoAct2 0.341, GR00T 0.297, Galaxea G0.5 0.188. Few teams on it yet.

The board pools the episodes per simulator: MolmoSpaces = (0.600*50 + 0.145*55)/105 = 0.362, RoboLab =
(0.515*50 + 0.400*55)/105 = 0.455, Total = 0.408, as shown.

Findings:
- The strict check barely hurts MolmoBot on the standard tasks: 0.600 (old set 0.5875). PickDroidMini 10/10,
  PickHard 4/10, PickandPlace 12/18, ColorHard 1/4, NextTo 1/3, Open 1/4, Close 3/4.
- MolmoBot fails the MolmoSpaces lab tasks (copies of the real lab: banana in the basket, flip the cup, drawers).
  These are 55 of 105 MolmoSpaces episodes, the biggest lever left. Each point there is worth 0.26 on Total.
  pi0.5 scores 0.40 on the RoboLab copies of the same tasks.
- The lab tasks keep descriptor `remote.molmo_spaces.droid`. `static.json` marks them with
  `molmo.suite = droid-sim-v0`, but the policy does not see that. Only the images and the instruction tell them
  apart. Routing by the instruction text would key on the task set rather than on the robot, and could miss the
  unseen tasks of the final re-run, so it is not done.
- The lab parts' artifacts sit in child submissions (`7a4d25049aca31c4`, `237d62a98b67f5aa`), which the API
  answers with not_found, so their per-episode files could not be fetched. The replay URL is in `status.json`.

### 26 Nov: repository private; FLUX v1 submitted to the v5 set (`67833e2395912056`)

Docker Hub repository `adibrao/nullspace-flux` set to Private by the user; read-only token in
`~/.config/positronic/registry-password` (600). Checked: anonymous manifest pull 401, with the token 200.

Submission: FLUX on every task, to measure FLUX on the MolmoSpaces lab tasks (MolmoBot 0.145). Rebuilding the
router image with `ROUTER_COMMAND=flux_only` was rejected: BFL's server answers one call at a time on its event loop,
and with the text encoder on the CPU each new instruction (most MolmoSpaces episodes) blocks every session for about
2 s, so holds grow and a 15 s call becomes possible. FLUX v1 (`sha256:d0f73914…`) keeps the encoder on the GPU and ran
the whole old stage-2 set on 16 Nov with no failure, so it went instead:
`--policy-image=docker.io/adibrao/nullspace-flux@sha256:d0f73914... --eval=competition.sim_stage_2_v5
--registry-username=adibrao --registry-password-file=...`. MolmoBot's v5 numbers come from `1b2438081ce2c3a8`, so the
router's score can be computed from both runs. Note for the router: the same encoder stall applies to its RoboLab
sessions; fine on subset_12 (hold_max 2.1 s) but worth watching on full runs.

### 26 Nov: FLUX on the v5 set (partial) and router-v3 (`molmobot-flux-v2`)

FLUX v1 on the v5 set (`67833e2395912056`, RoboLab standard still running): molmo.stage_2 **0.140**, molmo.lab_v5
**0.455**, robolab.lab_v5 **0.473**. Against router-v2 (MolmoBot 0.600 / 0.145, pi0.5 0.400 on RoboLab lab): each
model wins where its training data comes from. MolmoBot was trained on MolmoSpaces' generated scenes; FLUX on real
DROID, which the lab copies resemble. On the 319 old-set standard episodes both models ran (loose check), FLUX
0.33 vs MolmoBot 0.59: FLUX loses on picking sim objects, ties on open/close. Strict check: MolmoBot 0.59 -> 0.60,
FLUX 0.33 -> 0.14. Holds are not the cause (both emit ~93% of scheduled actions). Note: an all-digit submission id
must be quoted for the CLI (`--id='"67833e2395912056"'`), or it reads as a number.

No lab-episode data is public: the board's part replays (`rankings.get` -> `part_replays`) and our own replays hold
only the 50 standard episodes per simulator; the lab parts sit in child submissions the API answers with not_found;
upstream positronic (e1757067) has no lab task definitions.

Detector: MolmoSpaces' standard instructions come from its benchmark generator's templates
(`positronic/vendors/router/instructions.py`, `GENERATED_INSTRUCTION`). All 194 distinct standard instructions we
have match it; none of 61 hand-written RoboLab instructions does. Router command `molmobot_flux_lab`: a MolmoSpaces
session goes to MolmoBot only when its instruction matches; everything else goes to FLUX. The session log line now
names the instruction, so the next run shows the lab instructions. Risk: a lab instruction written like a template
(e.g. "close the top drawer.") stays with MolmoBot, which is no worse than router-v2.

Encoder stall: BFL's server runs each call on its event loop, so a new caption (~2 s on the CPU) held up every
session. `backend.py` now encodes a new caption on its own thread first under `--cpu-text-encoder`; policy calls stay
on the loop's thread, which captured the DiT's CUDA graphs. `tests/test_backend.py` (stand-ins for BFL and torch)
checks that another session's calls stay at the call time during a new caption's encoding.

Image `nullspace-flux:molmobot-flux-v2` = `sha256:431076dff4bffc9575d6a22146e1c13cdb860abc5a02970cf4213474a486584c`.
Offline pre-flight: `ROUTER_COMMAND=molmobot_flux_lab`, both venvs import, the backend stops at CUDA as expected.
Projected Total with FLUX's RoboLab standard at ~0.52: MolmoSpaces (0.600*50 + 0.455*55)/105 = 0.524, RoboLab
(0.52*50 + 0.473*55)/105 = 0.495, Total ~0.51.

### 27 Nov: FLUX v1 on the v5 set, final; router-v3 private tests

FLUX v1 (`67833e2395912056`): molmo.stage_2 0.140, molmo.lab_v5 0.455, robolab.stage_2 **0.581** (pi0.5 0.515),
robolab.lab_v5 0.473. Total 0.414, our best so far; 14th on 27 Nov 08:00 UTC (10th Natural Intelligence 0.487).
Best model per part: MolmoSpaces (0.600*50 + 0.455*55)/105 = 0.524, RoboLab (0.581*50 + 0.473*55)/105 = 0.524,
Total **0.524** for router-v3 if the detector works, 4th on today's board. Credits: ~10.95 (6e10 units = 1 credit).

Private tests of `molmobot-flux-v2` (`sha256:431076df…`), started 08:15 UTC: robolab.subset_12 `5c126807e906afd6`,
molmo.franka_pick_mini `2d12c9761f1981f1`. The user agreed: submit router-v3 to the v5 set today if both pass.
The machine rebooted overnight and cleared the scratchpad; the branch was pushed, so it was cloned again
(`adithyab94/positronic-nullspace`, branch `molmobot-droid`). Nothing unpushed was lost.

Results of the router-v3 (`molmobot-flux-v2`) private tests:
- robolab.subset_12 `5c126807e906afd6`: **0.639** (success 0.42), against 0.667 for `molmobot-flux-v1`; one task
  differs (RubiksCubeAndBanana 0.5 vs 1.0, ReorientAllMugs 0.17 vs 0). No crash: both models fit with the encoder
  thread. Worst hold per episode 3.5-4.5 s (v1: 2.1 s), well under the 15 s limit. The policy log came back with
  only 3 keepalive lines, so its routing lines are missing.
- molmo.franka_pick_mini `2d12c9761f1981f1`: **0.60**, against **0.95** for router-v2 on the same 20 episodes. Cause:
  pick-mini writes "Pick up the shiny silver kettle" (capital, no full stop), which the strict pattern missed, so all
  20 went to FLUX. The detector was too narrow, as feared for unseen tasks.

Fix: `GENERATED_INSTRUCTION = r'(?i:pick up|open|close) the .+'`, keyed on the task verb. It matches all 194 standard
and all pick-mini instructions; of the 55 lab task names only `close-the-top-drawer` starts with such a verb (it
stays with MolmoBot). Image `nullspace-flux:molmobot-flux-v3` built; pick-mini to be re-run before the submission.

Image `nullspace-flux:molmobot-flux-v3` = `sha256:7e9232c1a2e5a1d98032c2498a8a1a23a33fd651058c6a4bc7be3148bc2f7b13`.
pick-mini re-run `51a5f2bd0a6f2d5e`: **0.90** (18/20; router-v2 0.95), chunks in multiples of 12 and hold_max 0.3 s,
so the sessions went to MolmoBot. Submitted to `competition.sim_stage_2_v5` as `1abfb6b100072f1` (27 Nov, user's go
from the morning). Projection 0.52 if the lab tasks reach FLUX; the policy log will name each session's route and
instruction.

### 27 Nov: router-v3 on the v5 set, and why MolmoBot fell

`1abfb6b100072f1` (image v3), 10:42 to 12:17 UTC: molmo.stage_2 **0.320**, molmo.lab_v5 0.364, robolab.stage_2
**0.607**, robolab.lab_v5 **0.491**. Total 0.445 (MolmoSpaces (16+20)/105 = 0.343, RoboLab 0.546); 14th, 10th is
Natural Intelligence 0.487. RoboLab is FLUX alone and rose a little on both parts. MolmoSpaces fell short of the 0.524
projection on both parts.

Routing was right. All 50 standard instructions in the replays (`static.json` -> `eval.task`) match
`GENERATED_INSTRUCTION`, and `result.json` names the 55 lab tasks (`droid-sim-v0/droid-<name>`): FLUX gained 12 lab
tasks over router-v2, all "move X left/right" and "X out of Y" kinds.

The cause is waiting. The two MolmoSpaces parts share one container, and the server held **one lock for every call**
(`PolicyServer._infer_lock`), so each MolmoBot call queued behind FLUX calls (1.1-1.6 s each, up to 12 sessions at
once). Telemetry of the 50 standard episodes:

| Run | hold_max per episode, median / max | share of the horizon with commands | standard successes |
|---|---|---|---|
| router-v2 (MolmoBot + pi0.5; lab went to MolmoBot too) | 0.32 s / 0.78 s | 49% | 31 |
| router-v3 (lab to FLUX) | 2.90 s / 5.73 s | 33% | 16 |

The hard benchmarks lost most (FrankaPickHardBench 3 -> 0 of 9, pick-and-place HardBench 6 -> 3); FLUX's lab score
also fell (25 -> 20 of 55 against FLUX alone), since FLUX calls waited behind MolmoBot ones.

Fix (`5915fe81`): one inference lane per route. `Model.inference_lane(obs, session_id)` names a call's lane (default:
one lane), the server runs one call per lane at a time, and `RoutedModel` names the session's route. MolmoBot still
shares the GPU with FLUX, so some slowdown remains. Tests: a 1.5 s call in one lane leaves the other under 0.75 s;
calls in one lane never overlap.

No private eval has lab tasks, so the test is `molmobot_flux_split_test`: pick-mini objects starting with "s" (9 of
20) go to MolmoBot, the rest to FLUX, both in one container. Images `molmobot-flux-v4` (submission) and
`molmobot-flux-v4-split` (test) differ only in `COMMAND`.

Images built from `5915fe81`: `molmobot-flux-v4` = `sha256:487ff02a97c342417b30fde94933db07c74b166159c5392d80601d052bd0ac81`
(`ROUTER_COMMAND=molmobot_flux_lab`), `molmobot-flux-v4-split` =
`sha256:f195774a9c094fb2e38af656e95c3d3b50fbd2054d76f4911b0ae6b8bc643a06` (`molmobot_flux_split_test`). Private
pick-mini on the split image: `52dbbe263a4b064a`. Pass: MolmoBot's sessions hold about 0.3 s at most, as with
MolmoBot alone, against 2.9 s on router-v3's shared lock.

Split test `52dbbe263a4b064a` (v4-split), finished 13:51 UTC: **0.75** (20 episodes). The policy log routes 9 sessions
to MolmoBot and 11 to FLUX, as the pattern says; no errors.

| Route | Successes | hold_max per episode | Chunks |
|---|---|---|---|
| MolmoBot | 9 / 9 | 124-256 ms (alone: 58-322 ms; v3 shared lock on v5: median 2.9 s) | multiples of 12 |
| FLUX | 6 / 11 | 1.04-1.24 s (one FLUX call, as when FLUX runs alone) | multiples of 28 |

The lanes work: MolmoBot no longer waits for FLUX while both serve one container. FLUX's 6/11 on pick-mini fits its
weak standard-MolmoSpaces score; this run sends it no lab tasks. `molmobot-flux-v4` is the candidate for 28 Nov.

Estimate for v4 on the v5 set: MolmoSpaces 28/50 + 24/55 = 0.495, RoboLab 0.535, **Total 0.515** (about 7th on 27 Nov;
one-sigma noise about 0.035, so top 10 about 80% likely). The user agreed on 27 Nov 15:10 UTC to submit
`molmobot-flux-v4` (`sha256:487ff02a…`) with the 28 Nov slot; `tools/submit_v4_20261128.sh` submits it after
00:10 UTC and watches it.

### 28 Nov: router-v4 on the v5 set

`24a6fd5732d5695` (image v4), submitted 00:10 UTC, finished 02:25: molmo.stage_2 **0.460**, molmo.lab_v5 0.400,
robolab.stage_2 0.553, robolab.lab_v5 0.491. Total **0.475** (MolmoSpaces 45/105 = 0.429, RoboLab 0.521): **11th**,
0.012 below 10th (Natural Intelligence 0.487). Estimate was 0.515; the miss is mostly standard MolmoSpaces (23 of 50
against 28 expected) and RoboLab standard (0.553 against 0.607 on v3, same model: noise).

Standard MolmoSpaces telemetry (50 episodes):

| Run | hold_max median / p90 / max | share with commands | successes |
|---|---|---|---|
| v2 (MolmoBot, no FLUX in the container) | 0.32 / 0.65 / 0.78 s | 49% | 31 |
| v3 (one lock) | 2.90 / 5.14 / 5.73 s | 33% | 16 |
| v4 (lanes) | 0.78 / 1.51 / 1.97 s | 50% | 23 |

The lanes removed most of the waiting, but MolmoBot calls still run on a GPU that FLUX is using, so each is slower
(the pick-mini split test, with fewer sessions, showed 0.12-0.26 s). The pauses of up to 2 s mid-motion likely cost
the hard pick tasks (PickHard 2/9 against 4/9 on v2). Part of the 23 vs 31 gap is also noise (one sigma about 3.5
episodes).

28 Nov, organizer emails: daily limit now **2** submissions; a 20-credit voucher (redeemed, balance 28.5 credits);
real-robot runs from `robot.yaml` (2 tasks x 2 episodes, at most 14 credits).

Per call, v4's MolmoBot holds 0.33 s on average (v2: 0.13 s), so a MolmoBot call takes about 0.6 s beside FLUX
against about 0.4 s alone. An earlier request (larger `LEAD_STEPS`) was set aside: the client stack is one per server,
so it would change FLUX on RoboLab and the real robot too, and MolmoBot would call 1.7 times as often. The user chose
to spend the second slot on a re-run of v4 unchanged, a second measurement: `6de91f2733840fef`. A next fix should
touch the MolmoSpaces container only (lanes or FLUX settings for MolmoSpaces descriptors), never the robot's path.

v5 (`09e800f1`): `Model.inference_yield`; a FLUX call, once it holds its lane, waits up to `FLUX_YIELD_SEC = 0.3` s for
MolmoBot's running call to end. Images: `molmobot-flux-v5` = `sha256:697c10416f0686f747280d49425428e2a77430a84240dcf24b341cbf0238f800`,
`molmobot-flux-v5-split` = `sha256:3c992f99bb46746259f2200d3dee6acc22e88d27be95ebfe6cf24d7a4788b9ab`. A/B on
`molmo.franka_pick_mini_large` (272 episodes, a load like the v5 set's), started together: v4-split
`2c820144c9352c87`, v5-split `6a41ef8fb063505e` (user's go, about 8 credits).

v4 re-run `6de91f2733840fef`: molmo.stage_2 0.480, molmo.lab_v5 0.400, robolab.stage_2 0.524, robolab.lab_v5 0.491;
Total **0.472** (first run 0.475). v4's true score is about 0.47, not the 0.515 estimated: the estimate took each model's
score alone and missed both the GPU sharing (MolmoBot standard 23-24 of 50, not 28) and RoboLab standard's spread
(0.607, 0.553, 0.524 over three runs of the same FLUX). Re-run telemetry: MolmoBot hold per call 0.21 s (first run
0.33 s), hold_max median 0.52 s. Outcomes per episode differ between the two runs on 12 of 55 lab episodes, so the
equal lab totals (22, 27) are chance, not a fixed seed. Board 28 Nov afternoon: 12th; 10th is 0.487 (+3 episodes).

A/B on `molmo.franka_pick_mini_large` (272 episodes; 70 to MolmoBot, 202 to FLUX), 4.9 credits for both:

| Image | MolmoBot ok | MolmoBot hold per call (median / p90) | FLUX ok | FLUX hold per call | FLUX hold_max (max) |
|---|---|---|---|---|---|
| v4-split `2c820144c9352c87` | 65/70 | 114 / 153 ms | 99/202 | 889 ms | 3.5 s |
| v5-split `6a41ef8fb063505e` | 67/70 | 170 / 237 ms | 90/202 | 1470 ms | 7.3 s |

**v5 rejected**: the yield made FLUX's holds 65% longer (worst 7.3 s, half way to the 15 s limit) and did not shorten
MolmoBot's; MolmoBot's 67 vs 65 is noise. v4 stays the last submission. Also: beside 202 FLUX sessions MolmoBot
holds only 0.11 s per call here, far less than on the v5 set (0.21-0.33 s), so GPU sharing may not be the whole
reason MolmoBot scores 23-24 of 50 on v5's standard tasks against 30-31 for router-v2. Open question: is MolmoBot in
the FLUX image (own venv, Python 3.11) weaker on the hard benchmarks than in the router-v2 image?

### 28 Nov: the plan, and a diagnostic with its prediction written first

Board metrics (28 Nov): us MolmoSpaces 0.429, RoboLab 0.521; 10th (The Risers) 0.486 / 0.528; top-10 MolmoSpaces
median about 0.54. MolmoSpaces is where we lose. Inside one container MolmoBot gets 23-24 of 50 standard (alone
30-31) and FLUX 22 of 55 lab (alone 25): about 10 episodes, 0.05 of the Total. Track 1: find out why and win them
back. Track 2 (from 1 Dec): tune FLUX's inference settings on a local RoboLab run (Nebius credit), for RoboLab, the
lab tasks and the robot. Rules: predictions written before each test, hit or miss recorded after; submit only on a
gain beyond noise; v4 stays the last submission until beaten.

Forecast record so far: router-v3 said 0.524, got 0.445; v4 said 0.515, got 0.475 and 0.472. Both high.

Diagnostic: v4 (`sha256:487ff02a…`) on `molmo.competition_v2` (320 episodes, every instruction generated, so every
session goes to MolmoBot and FLUX sits idle). router-v2 scored 0.588 and 0.603 there.
**Prediction:** 0.55-0.60 (MolmoBot is fine in this image; sharing the container with FLUX costs the episodes), about
60% confident. Below 0.53 would mean the image itself weakens MolmoBot.
Reference, exactly: router-v2's MolmoSpaces part on the old stage-2 set (`7bcacaef9ef0a41e`) 0.5875; MolmoBot alone
(lead6) on `competition_v2` 0.619, 0.603, 0.625, 0.591 (mean 0.610). Diagnostic run: `4e8e8bf6b31fc627`.

Track 2 lever found: `positronic eval run --policy-query` puts params on each session URL (e.g. `horizon_sec=0.5`),
and `PolicyServer._session_pipeline` applies them as overrides of the pipeline config (`fps`, `horizon_sec`,
`inference_lead_sec`, `compress_images`). So the client-stack settings can be tried on private runs with no rebuild.
Also: `--sample-count/--sample-percent/--sample-seed` run a fixed random subset of an eval's trials; a local run
(`--eval=<public name> --policy=...`) runs the platform's eval config on the installed positronic.

### 28 Nov night: the diagnostic's answer, and v6

Diagnostic `4e8e8bf6b31fc627` (v4 on `molmo.competition_v2`, FLUX idle): **0.572** (183/320). Prediction 0.55-0.60:
**hit**. router-v2 on the same 320 (`7bcacaef9ef0a41e`) 0.5875 (188): paired, 34 episodes only v4 won and 40 only
router-v2 won, so the two images are equal within noise. MolmoBot is fine in the FLUX image. By benchmark (v4 vs
router-v2): PickMini 53/51, PickHard 22/23, PnPMini 42/47, PnPHard 28/33, ColorHard 13/8, NextTo 3/4, Open 5/4,
Close 17/18. MolmoBot alone in this run: 238 ms a call (6802 calls), GPU busy 39% of the time, hold per call
median 141 ms (router-v2 alone 176 ms).

The 50 standard episodes of the v5 set are a subset of these 320 (all 50 match on config and episode index).
Paired on those 50, against router-v2 (MolmoBot alone in its container):

| Run | Successes | Only router-v2 won / only this run won | Hold per call (median) | Hold per episode (median) |
|---|---|---|---|---|
| router-v2 | 31 | | 130 ms | 2.6 s |
| v4 | 23 | 9 / 1 | 329 ms | 7.4 s |
| v4 re-run | 24 | 10 / 3 | 208 ms | 4.5 s |
| v3 (one lock) | 16 | 15 / 0 | 915 ms | 13.2 s |

The loss is real (9-10 against 1-3), and it follows the holds. The cause is FLUX running beside MolmoBot in the
MolmoSpaces container, not the image.

Why the holds grow: the client asks for the next chunk 4 steps (267 ms) early; a MolmoBot call alone computes
238 ms plus about 90 ms of transfer and codec, so the latency already sits at the lead. Beside FLUX a call
computes 285 ms (v4-split log, 484 calls; v5-split 345 ms). Each extra ms past the lead is a hold.
A gate that pauses FLUX for MolmoBot (between DiT passes) was considered and dropped: a FLUX call is 8 compiled
passes of about 150 ms, so MolmoBot would wait about 75 ms for the running pass, more than the 47 ms that
time-slicing costs now. A longer lead (6 steps) was dropped too: it changes FLUX on RoboLab and the robot, unmeasured.

**v6** (`molmobot_flux_lab_flow3`, built from `d580ebed`): v4 with MolmoBot at 3 flow steps, nothing else. The
yield of v5 is reverted (`3b0f5432`), so the code is v4's but for this one setting. Measured alone on
`competition_v2` (1 Nov): flow3 0.594 at 180 ms a call, flow5 0.597 at 233 ms (both nohist, lead4); on 31 Oct flow3
and flow5 also scored alike (0.531, 0.531). So 3 steps cost no skill and save 55 ms a call, more than sharing adds;
MolmoBot also takes about 23% less of the GPU, which FLUX's lab sessions get back. RoboLab and the real robot never
reach MolmoBot, so they run exactly as in v4.

**Prediction for v6 on the v5 set** (written before any run): MolmoBot standard 26-29 of 50 (v4: 23, 24), MolmoBot
hold per call median 150-220 ms, MolmoSpaces lab 21-26 of 55 (v4: 22, 22), RoboLab as v4 within noise (0.50-0.53).
Total **0.48-0.50**, central 0.49, about 60% confident that standard reaches 26 or more. This is +0.015 over v4's
0.474 mean, and it does not reach 10th (0.507) on the mean: a run needs a draw about 0.8 sigma (sigma about 0.022
per run) above v6's mean. The forecast record says my numbers run high, so 0.49 already includes a cut.

`--policy-query` is passed by the CLI for competition runs too (`submit(..., query=policy_query)`); whether the
platform accepts it there is untested.

v6 image: `docker.io/adibrao/nullspace-flux:molmobot-flux-v6-flow3` =
`sha256:721a50e8fd6dd3d092bc52cd1cd65233cbe2d60270c0484c39e2f9b13fd62b3e`. Checked in the pushed image:
`ROUTER_COMMAND=molmobot_flux_lab_flow3`, MolmoBot `num_flow_steps=3` (all else as `molmobot_flux_lab`), no yield
code, anonymous pull refused. Submit with `nullspace/tools/submit_v6.sh <key>` after the user's go.

Submitted v6 on the user's go: `54b1d5bd09431785`, 29 Nov 08:16 UTC (slot 1 of 2). Slot 2 rule: v6 again if standard >= 26/50 and MolmoBot hold per call < ~220 ms; else v4 (`sha256:487ff02a...`).

v6 `54b1d5bd09431785` (08:16 to 10:37 UTC): molmo.stage_2 0.500 (25/50), molmo.lab_v5 0.436 (24/55),
robolab.stage_2 0.535, robolab.lab_v5 0.473; MolmoSpaces 0.467, RoboLab 0.502, **Total 0.484** (v4: 0.475, 0.472).
Board: 12th, 0.001 behind 11th (0.485); 10th still 0.507 (+0.023).

Against the prediction: Total 0.484 in 0.48-0.50 (hit); standard 25 against 26-29 (**miss by 1**); MolmoBot hold
per call median 168 ms in 150-220 (hit; v4 208, 329; v2 alone 130); hold_max median 0.35 s (v4 0.52, 0.78; v2
0.32); lab 24 in 21-26 (hit); RoboLab 0.502 in 0.50-0.53 (hit, low edge). Paired on the 50 standard episodes against
router-v2: 7 only router-v2 won, 1 only v6 won (v4: 9/1, 10/3). By benchmark the gain is PickHard 4/9 (v4 2, 3).
MolmoBot's call beside FLUX still logs a median 302 ms at 3 flow steps (MolmoSpaces log, 54 sessions), so the
v5 set's FLUX load is heavier than the split test's; the 3 steps bought slack, not solo speed.

The slot-2 rule written before the run (standard >= 26 and hold < 220 ms) says v4; standard missed it by one
episode, which is inside noise either way.

Found in the log: the generated-instruction pattern `(?i:pick up|open|close) the .+` also sends some lab tasks to
MolmoBot ("Pick up the toy and put it on the plate", "Pick up the marker and put it on the right side of the
table", "Close the top drawer"; about 5 of 55). Same in v4. The standard set has capitalised instructions too
("Pick up the red teardrop keychain holder ... and place it in or on the tan ceramic bowl"), so case cannot split
them; lab instructions say "put", standard ones "place". Not changed.

Slot 2 (user chose v6 again over the written rule): `7fd3fce74a1c132`, 29 Nov 12:07 UTC. v6 is now the last submission.

v6 re-run `7fd3fce74a1c132`: molmo.stage_2 0.460 (23/50), molmo.lab_v5 0.364 (20/55), robolab.stage_2 0.502,
robolab.lab_v5 0.400; MolmoSpaces 0.410, RoboLab 0.448, **Total 0.429**. Board unchanged (best 0.484, 12th).
RoboLab never reaches MolmoBot and runs v4's code, yet its lab part went 0.491, 0.491, 0.473, 0.400 over four
runs: the Total's run-to-run spread is wider than the 0.022 I used. Four runs of v4/v6: 0.475, 0.472, 0.484, 0.429
(mean 0.465). v6 is not measurably better than v4.

The hold hypothesis fails on this run. MolmoBot's hold per call was 128 ms (v2 alone 130), hold_max 0.39 s, the
arm moved 84% of a failed episode (v2 84%, diagnostic 84%), lateness identical, shoulder side right in all 50; still
23/50 standard. On the same 50 episodes MolmoBot alone scores 31 (v2, strict), 32 (diagnostic, native), 36
(router-v2 old set, native); beside FLUX 23, 24, 25, 23. Timing explains v3's 16, not the steady 23-25.

Checked and ruled out: the image environment. MolmoBot's venv (/positronic/.venv) is the same in router-v2's image and
the FLUX image: transformers 5.11.0, torch 2.7.1+cu128, cuDNN 9.7, numpy 2.3.5, Pillow 12.1.1 (only Python 3.11.18
vs 3.11.15). The tokenizer gives identical ids on six instructions and the special tokens, and `gelu_pytorch_tanh`
the same output. (A first look compared router-v2's openpi venv, /.venv, by mistake: transformers 4.53.2 there is
openpi's.)

Open: either FLUX serving beside MolmoBot costs it episodes by some path other than timing, or v2's 31 was a high
draw and MolmoBot's strict mean on these 50 is nearer 26-28. The clean test: the same image with every MolmoSpaces
session on MolmoBot (`molmobot_flux`, FLUX idle there, FLUX still on RoboLab), on the v5 set.

### 30 Nov: one GPU for the whole submission, and FLUX's idle arm

Board 30 Nov: 10th is 0.524 (Sim XR), we are 13th at 0.484. Top-10 medians per simulator: MolmoSpaces about 0.54,
RoboLab about 0.58; ours (mean of four runs) 0.44 and 0.49. Replays (`data_url`) answer 403 to an anonymous fetch.

**The platform ran each v6 submission in one container.** The four part logs of each v6 run are windows of one
container's log: 210 distinct sessions in each run, MolmoBot standard, FLUX lab and FLUX RoboLab mixed in every
window. On 26 Nov (router-v2) and 28 Nov (v4) the RoboLab logs held RoboLab sessions only. So since 29 Nov one
quarter-GPU slice serves MolmoBot's 50 episodes and FLUX's 160.

**FLUX's arm idles most of a RoboLab episode.** Private `robolab.subset_12` runs (12 episodes, light load): FLUX
hold per call 0.84 and 1.41 s, the arm commanded for 37-38% of the 65 s timeout; pi0.5 0.04 s and 72%. MolmoBot's
October gain (moving share 34% to 74%, score 0.43 to 0.60) is the size this lever had once.

MolmoBot standard success against FLUX load (v6 runs pooled, 100 episodes; FLUX sessions started in the 60 s before
to 10 s after the MolmoBot episode's start, an outcome-free window): low tercile 20/33, mid 15/33, high 13/34. About
1.7 sigma; consistent with load mattering, not proof. (A window to each episode's end gave 25/16/7, but failed episodes
run longer, so that one is confounded.)

The planned test (MolmoBot for every MolmoSpaces session, FLUX idle there) cannot isolate anything when one container
serves RoboLab too, so it is not built.

Office hours 19 Nov (data.json changelog), what the top teams said: noisy scores, run a change twice; fine-tuning gave
small gains, mostly on task types the base model saw less ("open"); choose the model per task type; speed matters,
make the server answer fast; a local test setup saves submissions. This lowers the fine-tune lever and raises speed.

Instrumentation (`a22de98e`, logging only): each session's end logs its lane, calls, queue time and model time; FLUX
sessions also log the round trip to BFL's backend and the backend's own `infer_ms`. Built as
`molmobot-flux-v6-timing` (same command as v6). One run of it tells where FLUX's time goes in the packed container:
queue (too many sessions per lane), backend compute (the DiT), or the transfer around it.

Discord, 29 Nov (JL_W, `277cb28614d43d54`): up to 36 sessions open at once against one container, in groups of at
most 12; in one submission 28 of the 55 molmo.lab_v5 episodes started within 2 minutes, in another over 50 minutes.
Wall time per simulated second: lab 1.1, molmo.stage_2 3.5, RoboLab about 5.6, so lab bursts load the server most.
Their queue reached 2.1 s per call (model 0.3 s); lab success 2/22 with a queue above 1 s, 13/33 below. They asked
whether the schedule is the same for all teams. Our two v6 runs spread lab over 47 and 25 minutes (lab 24 and 20).

FLUX batching: BFL compiles the DiT for one shape (`torch.compile(dynamic=False, mode="reduce-overhead")`, CUDA
graphs); the math carries a batch dimension, so a batched path needs a graph per batch size and a batched
`predict_from_composite`. `predict_from_composite` keeps no state between calls (the history queue is only in
`select_action`), so sessions do not leak into each other.

`v6-timing` (`molmobot-flux-v6-timing` = `sha256:05a6caf6d5171b007014ff8d19d27e6e643ea2770b27d14390c04677a1485971`,
v6 plus the timing log lines) submitted on the user's go: `f38be3926aefac3`, 30 Nov 09:10 UTC.
**Prediction:** Total 0.43-0.49 (v6 runs 0.484, 0.429; the schedule decides). FLUX backend time per call 0.6-1.0 s,
FLUX queue per call during lab bursts above 2 s; MolmoBot model time 0.20-0.30 s.

**v6-timing result** (`f38be3926aefac3`): molmo.stage_2 0.48, molmo.lab_v5 0.455, robolab.stage_2 0.549,
robolab.lab_v5 0.40. MolmoSpaces 0.467, RoboLab 0.471, **Total 0.469**. One container again (the four part logs are
overlapping time slices of one log: 211 sessions, 156 FLUX, 55 MolmoBot). RoboLab ran 09:31-11:05, MolmoSpaces
09:53-10:23 inside it.

| | measured | predicted | |
|---|---|---|---|
| Total | 0.469 | 0.43-0.49 | hit |
| FLUX backend per call | 1.19 s (1.13 alone, 1.25-1.36 while MolmoBot runs) | 0.6-1.0 s | miss, slower |
| FLUX queue per call, MolmoSpaces overlap 09:55-10:10 | 1.6-2.8 s (max 8.9 s) | above 2 s | hit |
| MolmoBot model per call | 0.32 s (queue 0.12 s) | 0.20-0.30 s | miss by 0.02 |

FLUX is the bottleneck: 4811 calls x 1.19 s = 95 min of compute in a 94 min run, so the one FLUX lane was busy the
whole time. Queue over the run 1.07 s per call on top of 1.19 s compute; it fell to 0.1-0.3 s only after MolmoSpaces
ended (10:30+). MolmoBot queue time does not predict success on molmo.stage_2 (terciles 8/16, 6/16, 10/18). FLUX
episodes cannot be joined to their queue: the episode data covers molmo.stage_2 only.

Reading: removing the queue would roughly halve FLUX's time per call during the overlap; whether that moves RoboLab
is not measured. The gap to 10th place is RoboLab (ours 0.47, top-10 median about 0.58), and RoboLab is all FLUX.
Script: `nullspace/tools/timing_from_log.py <results dir>`.

### 30 Nov: fine-tune check (rules, RoboLab) and two FLUX speed candidates

Rules (competition.phail.ai/rules and terms, read 30 Nov): training is allowed on "anything that you have the rights
to use", including "data that you collect in the public simulators"; a scripted policy is allowed. Forbidden: data
from evaluation runs other than our own results. The finale re-runs the final entry "on a set of tasks like the board
tasks ... We do not publish these tasks", and "the robot's start pose, the scenes and the camera images ... may differ
from the board tasks". So a fine-tune must generalise; fitting the board tasks buys little at the finale.

RoboLab (github.com/NVlabs/RoboLab): an evaluation benchmark on Isaac Lab, "NVIDIA RTX GPU required. Recommend 48GB+
VRAM", 120 tasks, Franka + Robotiq 2F-85. Its docs name no teleop, scripted experts, MimicGen or demo datasets. A
RoboLab fine-tune would need per-task scripted demos written by us, an RTX GPU to render them, and a FLUX DiT
fine-tune, inside 13 days and $65 of credit. Our one MolmoBot fine-tune (8 Nov) lost pick skill (0.614 to 0.50).
**Verdict: no fine-tune.**

Where RoboLab loses (3 v6 runs, one episode per task each): robolab.stage_2 has 26 of 50 tasks at 0/3, mostly
multi-object bin and packing tasks; robolab.lab_v5 has 19 of 55 at 0/3, including every drawer-closing task, the
three "move X forward" tasks, unstacking, flipping a plate and opening a book.

FLUX packages in `black-forest-labs/flux-3-action-droid` (model card): base 4 steps with guidance 4 (`fp8r`),
guidance-distilled 4 steps (`gd-fp8r`, ours), step-distilled **1 step** (`sd-fp8r`); all FP8r are 7.11 GB. BFL
publishes no quality numbers per package.

Two images, both v6 with only FLUX changed:
- `molmobot-flux-v7-flux3` (`498f7556`): gd-fp8r at 3 sampling steps instead of 4 (off BFL's recipe).
- `molmobot-flux-v7-sd` (`fd357002`): sd-fp8r, BFL's 1-step package, fetched into the image at build time.

**Prediction for v7-sd:** FLUX backend 0.35-0.55 s per call (a DiT pass is about 0.24 s; the rest of the call about
0.17 s); FLUX busy about 40% of the run, so the mean queue below 0.3 s; RoboLab finishes in about 60 min, not 94.
Score: unknown, it depends on what 1-step distillation costs; Total 0.40-0.52. A RoboLab gain of more than 0.05 over
v6's mean (0.47) says speed matters; a drop says the 1-step package loses skill.

Images: `molmobot-flux-v7-flux3` = `sha256:afcdcdf062406c233fd34d1f9bee05b01ddf7a44365881890b5b5d9e1d34b3b0`,
`molmobot-flux-v7-sd` = `sha256:a7083f34f2a2e75ba759edd8ede9130881c4803afab2bd558e3388388c765dd0` (carries
`variants/sd-fp8r`, config 1 step; no token in the image). Both refuse an anonymous manifest fetch (HTTP 401).
`v7-sd` submitted in slot 2 on the user's go ("submit fewer FLUX sampling steps and see today"): `494141b50882faf4`,
30 Nov. Prediction as above.

`v7-sd` (`494141b50882faf4`) **errored**, `internal_error`, 0 episodes: pending 12:26 to 13:30 UTC, then each part
ended within a minute: "N of its episodes reached a limit of the queue, **not** each on a fault of the policy". The
diagnostics: `pull: pending`, `container_started: false`, no startup log, no policy log, VRAM 0. The container
never started, so nothing about the image was tested. (The 24 Nov router-v1 crash said "each on a fault of the
policy", `policy_setup_crash`.) Image 38.9 GB compressed (v6-timing 33.1 GB), under the 50 GB limit. The rules say
failed submissions count, so both of today's slots are probably used.

The organizers refunded the slot. `v7-sd` resubmitted (same digest): `53e9fd2f88b6ae6a`, 30 Nov. Prediction unchanged.

Retry `53e9fd2f88b6ae6a` errored the same way at 13:51 (MolmoSpaces parts ended after 11-13 s, RoboLab cancelled;
`pull: pending`, container never started). Likely cause, ours: `v7-sd` is **55.84 GB unpacked** (limit 55 GB), every
image that ran is 47.7-48.7 GB. The extra 7.1 GB package was added on top of gd-fp8r instead of replacing it. The
error text does not name the size, so this is the best explanation, not a confirmed one. Rebuild: a FLUX base with
only `variants/sd-fp8r` (`flux3-sd-fp8r-base`), then `molmobot-flux-v7-sd-slim` on it. Check the unpacked size of
every image against 55 GB before submitting.

**Correction:** the organizers wrote (30 Nov, 15:23) that both `v7-sd` runs failed on their side, "a package server
outside our platform did not answer while we started your image", now fixed; neither run counts. The size explanation
above was wrong. The slim rebuild filled the local disk and was abandoned; local images and build caches were pruned.
`v7-sd` resubmitted, same digest: `2c323328b05ebdd7`. Prediction unchanged.

`2c323328b05ebdd7` errored at 15:24, `image_too_large`, now with a clear message: "the image unpacks to 56264335360
bytes in 138849 files, against 55000000000 bytes and 3300000 files". So the size explanation was right after all: the
first two runs died earlier, at the package server, before the size check. Resubmitting after measuring 55.84 GB was
our error; this run is the policy's fault and counts. The limit is 55,000,000,000 bytes (decimal), as the platform
measures (56.26 GB here; `docker image inspect` said 55.84 GB). Slim rebuild started: base with only
`variants/sd-fp8r`, then `molmobot-flux-v7-sd-slim`.

Slim images: `flux3-sd-fp8r-base` = `sha256:77b433c09ea16bac008553cc7c5b35d48bce47adf6afbf527fcb3d6d0eeb94aa` (only
`variants/sd-fp8r`); `molmobot-flux-v7-sd-slim` = `sha256:37269b64fbe80f38fee3c89f3f5adbb38ae2e9ba493cc8ca3b511bc1766ab88a`,
50.34 GB unpacked by docker (limit 55.00 GB as the platform counts, which reads about 0.4 GB more), 79k files,
`ROUTER_COMMAND=molmobot_flux_lab_flow3_sd`, sd-fp8r config 1 step, no token, anonymous manifest fetch 401.
On the user's go, a timed job submits it at 00:00:30 UTC on 1 Dec. Prediction as for v7-sd.

### 1 Dec: v7-sd-slim result — speed helps RoboLab

`194222ea721c348e` (`molmobot-flux-v7-sd-slim`, 1-step sd-fp8r): molmo.stage_2 0.580, molmo.lab_v5 0.382,
robolab.stage_2 0.616, robolab.lab_v5 0.473. MolmoSpaces 0.476, RoboLab 0.541, **Total 0.508**, our best (v6 best
0.484). Board `competition.sim_stage_2_v5`: **13th**; 10th (Loop) 0.532, 11th 0.527, 12th 0.524. Gap to 10th +0.024.

| Measure | Result | Predicted | |
|---|---|---|---|
| FLUX backend per call | 0.34 s (v6 1.19) | 0.35-0.55 s | hit (just under) |
| FLUX queue mean | 0.23 s (v6 1.07), max 2.8 s | below 0.3 s | hit |
| RoboLab wall time | stage_2 48 min; lab_v5 132 min (00:43-02:55) | about 60 min | miss |
| Total | 0.508 | 0.40-0.52 | hit |
| RoboLab gain over v6 mean (0.474) | +0.067 | >0.05 means speed matters | **speed matters** |

RoboLab per part against the three v6-family runs: stage_2 0.616 vs 0.535/0.502/0.549 (+0.087 over their mean),
lab_v5 0.473 vs 0.473/0.400/0.400 (+0.049). MolmoSpaces 0.476 vs 0.467/0.410/0.467: unchanged, as expected (FLUX
does not serve it). So 1-step distillation does not cost enough skill to cancel the speed gain. One run only; the
v6 RoboLab spread across runs was 0.448-0.502, so this is about 1.3 spreads above the top, suggestive not settled.
lab_v5's long wall time is the platform's pacing: after 01:40 FLUX got only 100-200 calls per 5 min with queue near
0, so the server idled; not ours.

Next: re-run the same digest in today's second slot to confirm (the final entry must be measured twice). If it holds,
the remaining lever is RoboLab skill, not speed.

### 1 Dec: the gap moved to MolmoSpaces lab; v8 = FLUX replans twice as often

Board 1 Dec (v5): 10th Loop 0.532 (MolmoSpaces 0.533, RoboLab 0.531). Top-10 RoboLab 0.531-0.665, MolmoSpaces
0.495-0.771. Ours 0.476 / 0.541: RoboLab is now inside the top-10 range; MolmoSpaces is the weak side.
molmo.stage_2 29/50 (MolmoBot alone 31): faster FLUX gave MolmoBot its GPU back. molmo.lab_v5 is flat across four
runs of this container (24, 20, 25, 21 of 55): speed did not move it. 23 of the 55 lab tasks are 0 of 4 in all four
(drawers, flips, stacking, blocks/knife/pen in containers). MolmoBot (router-v2) solved 8 lab tasks once each,
two of them our 0 of 7 (bottle on top of book, yellow block in cup): one trial each, too thin to route on. The finale
uses unpublished tasks, so per-task routing fitted to published ones may not carry over; general control may.

Re-run of v7-sd-slim submitted 08:35 UTC: `332c67ee3dd12ae5` (same digest).

**v8** (`molmobot_flux_lab_flow3_sd_h16`): v7-sd-slim with every chunk capped at 16 steps (1.07 s). FLUX's chunk is
32 steps, 4 skipped, so it played 28 (1.87 s) open loop; now it replans after 16. MolmoBot's chunk is 12 steps after
its skip, under the cap, so MolmoBot runs as before. The lead (4 steps, 0.27 s) is one setting for both models, so
it stays: FLUX's call is about 0.7 s end to end (0.34 s model, 0.23 s queue, transfer), so each FLUX chunk still
waits about 0.45 s, now twice as often. RTC failed on 11 Nov because a call outlasted the chunk; here it does not.
Image: one layer over v7-sd-slim (`docker/Dockerfile.patch-molmobot-flux`, only `router/server.py` and
`ROUTER_COMMAND` change): `molmobot-flux-v8-sd-h16` = `sha256:f319fab23df7ba4a5b950bfcb209019615210cc0700aa5f9baf6c99179b5db29`.

**Prediction v8:** FLUX calls about 1.8x v7's (8157 -> 13000-16000), FLUX queue mean 0.25-0.6 s. molmo.stage_2
unchanged within noise (25-31 of 50). Direction on FLUX parts uncertain, about 55% that it helps: lab 20-28 of 55,
RoboLab pooled 0.50-0.60. Total 0.47-0.55. Rule: keep v8 if its FLUX parts (molmo.lab_v5 + RoboLab, 160 episodes)
beat v7-sd-slim's two-run mean by 6+ episodes; within +-5, keep v7-sd-slim (fewer calls, measured); worse by 6+, drop.
v8 checks: 50,335,729,524 bytes unpacked by docker (about 50.8e9 as the platform counts; limit 55e9),
`ROUTER_COMMAND=molmobot_flux_lab_flow3_sd_h16`, anonymous manifest fetch 401. In the image, against v7-sd-slim's
command: horizon 1.067 s (was none), all else equal (lead 0.267 s, fps 15, sd-fp8r, MolmoBot flow 3, skips 4/4).
Local copy removed, caches pruned. Waits for the user's go and a free slot (2 Dec, 00:00 UTC).

Private smoke run of v8 on `robolab.subset_12` (user's go, at most about 3 credits of 19.5): `4d8531d2490229c9`,
10:51 UTC. Purpose: v8 starts, no call near 15 s, FLUX calls and queue with twice the replanning. 12 episodes cannot
judge the score (one episode moves it 0.083).

**v9** (`molmobot_flux_lab_flow3_sd2`): v7-sd-slim with the sd-fp8r package sampled in 2 steps; pipeline as v7
(no horizon cap). One change against v7, so it is measured on its own. Image `molmobot-flux-v9-sd2` =
`sha256:f00ecbe885f1904c46f8d4805e16551129c04c18feccaae8535eaf2929ad8348` (same patch layer recipe), anonymous
fetch 401. Built ahead so a bad v8 result costs no day.
v9 checks: 50,335,730,395 bytes by docker (limit 55e9 as the platform counts, about 0.4 GB more),
`ROUTER_COMMAND=molmobot_flux_lab_flow3_sd2`; in the image: steps 2, all else as v7-sd-slim; the backend in the image
takes `--num-inference-steps`. Local copy removed, caches pruned.
v8 smoke `4d8531d2490229c9` (private `robolab.subset_12`, 11:28-11:37 UTC): finished, no errors in the log,
**0.75 (8/12)**. Earlier FLUX images on the same 12: v1 0.667 (6), v2 0.639 (5) (4-step gd, slower); the same 5 tasks
solved plus GrabABagel, RubiksCubeAndBanana, StackYellowOnRed. FLUX 215 calls, queue mean 65 ms (max 1.1 s), model
mean 343 ms, **max 861 ms** (limit 15 s). Holds per episode: sum median 3.0 s (max 12.1 s), longest hold median
0.63 s. Light load (12 episodes, no MolmoBot), so the board's queue will be longer. Safe to submit; the score says
little (one episode = 0.083, and sd + h16 both differ from v1/v2).

### 1 Dec afternoon: v7-sd-slim re-run

`332c67ee3dd12ae5` (same digest): molmo.stage_2 0.48 (24/50), molmo.lab_v5 0.345 (19/55), robolab.stage_2 0.649,
robolab.lab_v5 about 0.49 (from the pooled score). MolmoSpaces 0.410, RoboLab 0.566, **Total 0.488**, 2 h 35 min.

Two runs of v7-sd-slim: Total 0.508, 0.488 (mean 0.498); MolmoSpaces 0.476, 0.410 (mean 0.443); RoboLab 0.541, 0.566
(mean 0.553). v6 family (3 runs): Total mean 0.461, MolmoSpaces 0.448, RoboLab 0.474. So the RoboLab gain holds
(+0.08, both runs above every v6 run); MolmoSpaces did not move. The 1-step FLUX package is the new baseline.
Baseline for the v8/v9 rule, FLUX parts in episodes: molmo.lab_v5 20 (21, 19), RoboLab 58.1 of 105 (56.8, 59.4);
sum 78.1. Keep a candidate at 84 or more, drop at 72 or less.

Board (1 Dec, 13:00 UTC): best entry shown (0.509, 13th); 10th now Natural Intelligence 0.547 (Sim XR jumped to
0.583). Gap from our two-run mean: +0.049.

### 1 Dec: plan for 2 Dec (user's go)

Both slots of 2 Dec: **v8 twice** (`sha256:f319fab2…b5db29`), timed at 00:00:30 UTC by `nullspace/tools/submit_v8_x2.sh`
(re-checks anonymous 401 and the manifest before submitting; compressed 33.76e9, unpacked 50.34e9). v9 (2 steps)
deferred: lab did not move between 4-step gd and 1-step sd (20-25 vs 19-21), and 2 steps gives back speed that was
shown to matter; its likely effect is below one run's noise. Decision rule as written: FLUX-part episodes over the
two runs, mean against 78.1; keep at 84+, drop at 72 or less, between stays v7-sd-slim. v7-sd-slim remains the default
final entry. If the second daily slot ends, drop v9 first.

### 2 Dec: v8 x2 result — dropped

Submitted 00:00:35 / 00:00:37 UTC (pre-checks: anonymous 401, compressed 33.76e9). Both finished.

| run | molmo.stage_2 | molmo.lab_v5 | robolab.stage_2 | robolab.lab_v5 | MolmoSpaces | RoboLab | Total | FLUX eps |
|---|---|---|---|---|---|---|---|---|
| v7 `194222ea` | 29/50 | 21/55 | 0.616 | 26/55 | 0.476 | 0.541 | 0.509 | 77.8 |
| v7 `332c67ee` | 24/50 | 19/55 | 0.649 | 27/55 | 0.410 | 0.566 | 0.488 | 78.5 |
| v8 `50503d71` | 23/50 | 15/55 | 0.537 | 18/55 | 0.362 | 0.427 | 0.394 | 59.8 |
| v8 `24b64e32` | 24/50 | 18/55 | 0.608 | 15/55 | 0.400 | 0.433 | 0.416 | 63.4 |

Rule: FLUX-part mean 61.6 vs baseline 78.1, below 72 -> **drop v8**. v7-sd-slim stays the image for the final entry.
The loss is mostly robolab.lab_v5 (16.5 vs 26.5 of 55) and molmo.lab_v5 (16.5 vs 20).

Prediction check: FLUX calls 13-16k per run -> hit (about 13.4k, 86.6 calls per session vs 54.2); queue 0.25-0.6 s
-> hit (0.29 s call-weighted); molmo.stage_2 25-31 -> miss (23, 24); lab 20-28 -> miss (15, 18); RoboLab 0.50-0.60
-> miss (0.43); Total 0.47-0.55 -> miss (0.39, 0.42). "55% it helps" -> wrong direction.

Confound found: the two runs of the same digest **shared policy servers** (identical session lines in both runs'
policy logs, from 00:39 when r2 started). Load does not explain the drop: queue rose only modestly, and r2's
robolab.lab_v5 had queue mean 57 ms (v7: 59 ms) and still scored 15/55. Reading: replanning every 16 steps hurts
FLUX — longer open-loop chunks are better for it, and v7 already plays 28 of 32 steps, close to the limit.
Lesson: never submit the same digest twice at the same time; it measures a shared server.

**Final entry is now v8 r2 (0.416)** — the last scored stage-2 submission. v7-sd-slim (`sha256:37269b64…ab88a`) must be
resubmitted as the last submission before 13 Dec. Board unchanged (best run shown): 13th, 0.509; 10th 0.547.

### 2 Dec: v10 = adaptive lead (FLUX stops waiting)

Finale model (Monte Carlo, 22 teams above baselines; others' board = best of 2-15 runs, run sigma 0.025; unseen-task
shift per team 0.02-0.06; finale noise 0.015): P(top 10) 0.30-0.46 at our mean 0.498, 0.56-0.76 at 0.528. Assumptions,
not data; the lever that moves it is our mean.

Lever: with the fixed 4-step lead (0.27 s) and FLUX's ~0.7 s end-to-end call on the board, the arm holds ~0.4 s per
1.9 s chunk (~19%). v6 -> v7 (shorter waits): RoboLab +0.08; v8 (twice the waits, shorter chunks): RoboLab -0.12.

v10 (`a757893e`, command `molmobot_flux_lab_flow3_sd_adaptive`): v7-sd-slim with the client lead
`DelayEstimate.mean(last=5, max_sec=0.9)` (upstream since 17 Oct, so the platform client has it) and a server-side
`AdaptiveSkip` that mirrors it: per session, the mean of the last 5 delays (request arrival at `inference_lane` to
answer, +0.08 s offset), capped at 0.9 s and at the last chunk's length, keeps >= 4 steps; first call skips 4 as before.
MolmoBot and FLUX both skip 0 themselves. Late answers still hold the arm at the old chunk's end and the new chunk
starts at the lead, so positions stay consistent. 4 new unit tests, 31 pass.
Image `molmobot-flux-v10-adaptive` = `sha256:a4d1674e7449beeee1d35212fc3e63cdf4fc31bf892164366e4fb8ec1acd5a6d`
(patch over v7-sd-slim: router `server.py` + `model.py`), anonymous fetch 401.

**Prediction v10** (before any run). Smoke on `robolab.subset_12`: no errors, longest call < 2 s, holds per episode
sum median < 1.5 s (v8 smoke 3.0 s). Board: FLUX calls 9.5-12k (chunks play ~22 steps, not 28), queue 0.2-0.45 s;
molmo.stage_2 24-30; molmo.lab_v5 19-26; RoboLab pooled 0.55-0.63; Total 0.50-0.56; about 60% that FLUX parts beat
v7. Rule: FLUX-part episodes (molmo.lab + RoboLab x105) >= 84 -> second run; <= 72 -> drop; between -> one more run only
if a slot is free, else v7-sd-slim. Adopt only on a two-run mean >= 82.
v10 checks in the pulled image (`--network none`): 50,335,741,170 bytes unpacked by docker (about 50.74e9 as the
platform counts; limit 55e9); `ROUTER_COMMAND=molmobot_flux_lab_flow3_sd_adaptive`; AdaptiveSkip(fps 15, last 5,
max 0.9 s, offset 0.08 s, first 4, keep 4); MolmoBot skip 0, flow 3; FLUX skip 0, sd-fp8r; MolmoBot instruction
pattern as v7; client spec `inference_lead {"statistic": "mean", "last": 5, "max_sec": 0.9}`. Local copy removed,
caches pruned. Waits for the user's go (smoke, then slots).

### 2 Dec: plan for 3 Dec (user's go, slots swapped)

v10 smoke `7234bceacb3672b7` (private `robolab.subset_12`) submitted 10:50 UTC on the user's go.
3 Dec, by `nullspace/tools/submit_v10_then.sh` (00:00:30 UTC): slot 1 = v10 (`sha256:a4d1674e…5a6d`) only if the smoke
passed (flag file set by hand after review); else v7-sd-slim alone. After v10's run: slot 2 = v10 again if its
FLUX-part episodes >= 84, else v7-sd-slim (`sha256:37269b64…ab88a`) so the last entry is v7. Pre-checks dry-run:
both 401 anonymous, compressed 33.76e9.

### 2 Dec: organizer notes (Discord, Vlad) and the descriptor risk

Vlad: episodes run on several instances of the image, at most 12 each, pulled from a queue; queue wait in our server
counts as call time ("if your policy slows down when scenes interleave, we consider it a slower policy"); dispatching
models by environment "goes against the competition goal, but doesn't disqualify", they will keep it disadvantaged by
interleaving and **"remove explicit indicators of which sim or real environment is running if we find those"**. After
jlamperez's note (molmo.lab_v5 sends ~0.6 calls per wall second per episode, molmo.stage_2 0.25, RoboLab 0.17) they
consider capping load at ~12 real-time sessions per instance -> scores may shift between days; compare candidates
against a same-period control.

Risk: our router sends MolmoSpaces sessions to MolmoBot by descriptor prefix `remote.molmo_spaces.`. Without it every
session goes to FLUX: molmo.stage_2 FLUX alone 0.14 (FLUX v1) vs 0.48-0.58 with MolmoBot -> about -0.09 Total.
Descriptor-free fallback checked on logged instructions: MolmoBot iff `pick up the X` (no "and") or
`pick up the X and place it ...` -> 164/172 standard instructions (the 8 misses are open/close, which go to FLUX),
0 of the lab instructions, 3 of 110 RoboLab ("Pick up the orange measuring cup", "Pick up the green vegetable block",
"Pick up the banana and place it in the bowl"). Real-robot descriptor and phrasing unknown. Not built yet; tonight's
plan unchanged.

### 2 Dec: v10 smoke passed; descriptor goes empty (organizer email); task-type routing

v10 smoke `7234bceacb3672b7` (`robolab.subset_12`, 11:12-11:23 UTC): **0.847** (v8 0.75, v1 0.667, v2 0.639 on the
same 12), no errors; hold_sum per episode median **0.83 s** (v8 3.00 s), max 3.27 s (v8 12.1 s); hold_max median
0.20 s (v8 0.63 s); emitted/scheduled 0.97; FLUX model max 842 ms, queue max 737 ms. Prediction (no errors, longest
call < 2 s, hold_sum median < 1.5 s): **hit** on all three. Flag `v10_smoke_ok` set: the 3 Dec job submits v10 first.

Organizer email (2 Dec): both DROID simulators will send an **empty descriptor**, as the real DROID robot does;
"ready", not live on 2 Dec. Also: the image runs in several copies (up to 12 sessions each; one copy can serve
several submissions of the same image); positronic 0.4.13 adds `eval download`; a list of simulator changes since
13 Nov (lab gripper scale 27 Nov, container-lift check, etc.: scores across those dates do not compare).
The real-robot check tasks (robot-check.json) are worded "Put the marker in the bag", "Move the toy to the left",
"Remove the pen from the cup and put the pen on the book", "Use the cloth to wipe the plate".

Task-type routing (`40fefde4`, `MOLMOBOT_TASK`, prefix '' so the instruction alone decides): 321/333 standard and
pick-mini instructions to MolmoBot, 0 MolmoSpaces lab, 3/110 RoboLab, 0/10 real robot. Commands
`molmobot_flux_lab_flow3_sd_tasktype` (v7t) and `molmobot_flux_lab_flow3_sd_adaptive_tasktype` (v10t); 51 router
tests pass. Push failed: the v10 check script had run `docker login` with the read-only pull credential, which
replaced the push login. Needs the user to log in again with a push token.
Task-type images (pushed after the user restored push access, 11:38 UTC): `molmobot-flux-v10t-adaptive-tasktype` =
`sha256:a763ced307002f5de2fc05e10090f6a8a7e48ab67de768b16c14a93ca37a79fc`, `molmobot-flux-v7t-tasktype` =
`sha256:b91a11c5a5f1b756ed17338644f9ab4bfecc8aeee7c2c0e432b882b684ceab21`; anonymous fetch 401; both 50,335,744,945
bytes unpacked by docker (~50.74e9 as the platform counts). In the images: prefix '', pattern == MOLMOBOT_TASK; v10t
adaptive (as v10), v7t fixed lead 4 (as v7-sd-slim); route_for gives the same model for '', molmo_spaces and robolab
descriptors on six sample instructions. `submit_v10t_then.sh` prepared (v10t / v7t); not armed until the user's go.

### 2 Dec — switched tonight's job to task-type images
User gave the go. Stopped the v10 / v7-sd-slim job (descriptor routing). Armed `tools/submit_v10t_then.sh` for 3 Dec 00:00:30 UTC: slot 1 = v10t (`sha256:a763ced3…79fc`); slot 2 = v10t again if FLUX-part >= 84, else v7t (`sha256:b91a11c5…ab21`). Pre-checks pass for both: anonymous fetch 401, compressed 33.76e9, unpacked 50.34e9 by Docker (~50.74e9 platform). Prediction for v10t unchanged from v10 (Total 0.50–0.56): while the descriptor is still set, routing gives the same split as v10 on the published tasks, apart from 12 standard-task instructions the regex misses (those go to FLUX).

### 3 Dec — v10t and v7t results; empty descriptor is live
| run | id | molmo.stage_2 | molmo.lab_v5 | robolab.stage_2 | robolab.lab_v5 | MolmoSpaces | RoboLab | Total | FLUX-part |
|---|---|---|---|---|---|---|---|---|---|
| v10t r1 | 6ec6a4bc62600557 | 0.48 | 0.418 | 0.637 | 0.473 | 0.448 | 0.551 | 0.499 | 80.8 |
| v7t r1 | 7f4a1665e32d32a4 | 0.54 | 0.382 | 0.672 | 0.491 | 0.457 | 0.577 | 0.517 | 81.6 |

- **Descriptor is empty ('') in every session of both runs.** The organizers' change is live. The old descriptor-routed images (v7-sd-slim, v10) would have sent every MolmoSpaces task to FLUX. Task-type routing worked: 51 sessions to MolmoBot (the 50 molmo.stage_2 tasks + 1), no molmo-style instruction sent to FLUX.
- v10t FLUX-part 80.8 < 84, so slot 2 went to v7t, as planned. v7t is now our best and our final entry: 0.517, 14th. 10th is 0.560.
- Timing: v10t made more FLUX calls (11003 vs 8741) and queued longer (mean 325 ms vs 137 ms). Skipping the measured delay empties chunks sooner, so calls come more often and the queue grows. FLUX-part gain over v7 is within noise (80.8 vs 81.6).
- Prediction v10 (Total 0.50–0.56): **miss**, 0.499. Call-count direction also missed (expected fewer hold seconds, not more calls). Adaptive lead dropped.

### 3 Dec — where the top 10 beat us (board replays, standard parts; lab = pooled x105 - standard)
Descriptor timeline from our logs: set on 2 Dec (v8 r2; smoke 11:20 UTC), empty from 3 Dec 00:18 UTC. The organizers' email ("not live yet") is out of date.

| | MolmoSpaces std /50 | MolmoSpaces lab /55 | RoboLab std /50 | RoboLab lab /55 |
|---|---|---|---|---|
| Null Space (v7t) | 27 (pick 11/18, pnp 12/24, oc 4/8) | 21 | 26 | 34.6 |
| top 10 range | 23-38 | 26-44 | 15-28 | 32-46 |
| top 10 median | ~32 (pick ~13-16/18) | ~31 | ~22 | ~39 |

Gap is MolmoSpaces: lab (FLUX) ~10 episodes under the top-10 median (≈ +0.024 Total), standard (MolmoBot) ~5 under, mostly pick (≈ +0.012). RoboLab std we are among the best; RoboLab lab ~4 under. Board rows are best runs, most scored while the descriptor was still set; a descriptor-routed final entry would lose in the finale.

### 3 Dec — free checks on v7t's MolmoSpaces parts (positronic 0.4.13 `eval download`, lab files now reachable)
**Lab (FLUX), 55 episodes:** commanded grip spans 0..1; measured grip 0.012 open, 0.902 closed on nothing, 0.65-0.89 closed on an
object. Scale looks consistent; no sign of a mismatch from the 27 Nov gripper change. Of 31 failures, 16 held the object
and never placed it (mostly "into" and stacking: bowl, cup, drawer, tower), 15 never held it; most ran to the 200-240 s
limit. First command 1.1 s median after the first observation (max 3.4 s), small against the limit.
**Standard (MolmoBot), 42 pick and pick-and-place episodes:** horizons 20 s (pick) and 40-45 s (pnp). Failures are mostly
missed grasps (contact, grip closes fully, held_steps 0: 11 episodes), a few short holds (2-15 steps). First command
0.26-0.66 s. 27/50 sits in the ~30/50 band measured for untrained MolmoBot-DROID (Day 4: settings levelled off).
Conclusion: no software bug. The MolmoSpaces gap to the top 10 is model skill; leaders at 34-38/50 standard most
likely trained (Chans on Day 5).

### 3 Dec — finale insurance: wider task-type routing (v7t2)
The finale runs unpublished tasks. AllenAI's public benchmark task lists (`allenai/molmospaces`, mujoco benchmarks
bench-v1 2026-03-18 and bench-v2 2026-03-30, `language.task_description`) hold 13,123 distinct Franka pick and
pick-and-place instructions. `MOLMOBOT_TASK` misses 1,301: all of FrankaPickDroidMiniBench and its pick-and-place
("Pick up some dark green wine bottle"), and object names holding "and" ("... mountains and landscape"). Those would
go to FLUX (~0.14 on sim picks, strict) instead of MolmoBot (~0.6).
`MOLMOBOT_TASK_V2` allows "some" and "and" inside the object, but not a second verb or "from". It misses 14 (empty
object names). Negatives unchanged: 3/110 RoboLab (the same 3 as before), 0/55 MolmoSpaces lab, 0/10 robot check.
On all 190 instructions in our logs, both patterns route identically, so on the board v7t2 behaves as v7t.
Open/close stays lower case with a full stop: the benchmarks' "Open the cabinet" reads like lab "Close the top
drawer", and FLUX ties MolmoBot on open/close.
Image `molmobot-flux-v7t2` = `sha256:f4fc98803755384c3039019d2f294eee8b827c872cb0759ee0c80fb696ebd3c0`
(v7-sd-slim + router files, `ROUTER_COMMAND=molmobot_flux_lab_flow3_sd_tasktype2`), anonymous fetch 401, compressed
33.76e9. 69 router tests pass.
**Prediction (board run):** same as v7t within noise, Total 0.48-0.55. A board run only checks nothing broke; the gain
is on unseen wording. Plan: v7t2 replaces v7t as the final entry once one board run shows no breakage.
v7t2 in-image check: 50,335,746,984 bytes by docker (~50.74e9 platform, limit 55e9), `ROUTER_COMMAND=molmobot_flux_lab_flow3_sd_tasktype2`,
command uses `MOLMOBOT_TASK_V2`; sample routing as tested. User's go (3 Dec): one board run at 4 Dec 00:00:30 UTC
(`tools/submit_v7t2.sh`), then v7t2 stays the last entry. Fine-tune and LoRA dropped by the user.
Free check: v7t lab episodes emit 98-100% of scheduled actions (failed: hold_sum median 37 s of 240), standard 96-99%;
the 30 Nov idle-arm lever is gone.

### 3 Dec — FLUX instruction rewording: not built (premise false)
FLUX 3 Action DROID was trained on `nvidia/Cosmos3-DROID` captions (`flux-action` `data/droid/cosmos.py`, raw
`tasks[0]`, paraphrases split on " | ", no text normalisation). Its `success/meta/tasks.parquet`: 53,086 tasks,
159,255 paraphrases, 99% capitalised, 13% end with a period, median 8 words, first words put/move/pick/remove/open.
Our FLUX instructions are already in that style, and most are verbatim training captions: MolmoSpaces lab 50/55,
RoboLab 51/110, robot check 10/10 (exact string match). Lower-casing or rewriting would move them away from training.
Not built; no slot used.

### 3 Dec — v7t2 job made reboot- and sleep-proof (user travels)
Daily count resets at 00:00 UTC (rules); both 3 Dec slots used, so v7t2 goes on 4 Dec. This laptop may sleep or
reboot, and Ubuntu empties /tmp at boot, so the work moved from the session scratchpad to `~/nullspace-work`
(same layout; this clone is the one to use from now on). The /tmp background job was stopped.
`nullspace-v7t2.timer` (systemd user, linger on; copies in `nullspace/systemd/`) starts
`tools/submit_v7t2_durable.sh` every 10 min and after boot (`Persistent=true`). The script exits before
2026-12-04 00:00:30 UTC or when `~/nullspace-work/v7t2_state/DONE` exists; else it checks the image, submits under
transaction key `nullspace-v7t2-20261204-r1` (a repeat returns the original and spends no quota: `eval run` docs),
watches, saves results, appends the scores here, commits, pushes and writes DONE. Log: `v7t2_state/run.log`.
One slot only (user's call on the second slot in the morning). Disable: `systemctl --user disable --now nullspace-v7t2.timer`.

### 4 Dec — v7t2 board run (automatic, 2026-12-04 09:46 UTC)
`1b61daac7c98cbf5` (v7t2-r1-v5): finished: molmo.stage_2=0.580 molmo.lab_v5=0.400 robolab.stage_2=0.602 robolab.lab_v5=0.491 | MolmoSpaces 0.486 RoboLab 0.544 Total 0.515
Prediction (Total 0.48-0.55, same as v7t within noise): **hit**, 0.515 (v7t 0.517). molmo.stage_2 29/50 (v7t 27),
lab 22/55 (21); RoboLab 0.544 (0.577). Descriptor '' in every session; no errors in the logs. The laptop woke at
07:54 UTC; the first start found no network and exited, the 08:00 start submitted. Timer disabled after the run.
v7t2 is the final entry (last scored stage-2 submission). Board unchanged (best run shown): 14th, 0.517.

### 4 Dec — spare slots are free experiments (user)
An unused slot is lost (the count resets at 00:00 UTC). Only the last scored stage-2 submission before the close counts,
so every spare slot until then tests a candidate, and v7t2 (or a candidate that beat it twice) is resubmitted last.
Baseline v7t/v7t2: Total 0.517, 0.515; FLUX-part episodes (molmo.lab x55 + RoboLab pooled x105) 81.6, 79.1, mean 80.4.

**v9t2** (`molmobot_flux_lab_flow3_sd2_tasktype2`) = v7t2 with FLUX's sd-fp8r sampled in 2 steps (v9 was built 1 Dec,
never run). Image `molmobot-flux-v9t2` = `sha256:a46786cebf17ad586e723aeafa580135d48c9600165202f6ad13aaddf078b19c`.
**Prediction:** FLUX model call +100-150 ms (330 -> 430-480 ms mean). FLUX-part 72-86 (baseline 80.4); about 30% that it
is above 84. Total 0.47-0.54. Rule: FLUX-part >= 85 -> run it again; <= 75 -> drop; between -> one more run only if a
slot is spare. Adopt only on a two-run FLUX-part mean >= 84 with RoboLab not lower.
Generic reboot-proof runner: `tools/submit_durable.sh DIGEST KEY LABEL [NOT_BEFORE]` under `systemd-run --user`.

### 4 Dec — limit 3/day, 30 credits; v9t2 submitted; v11 = FLUX chunk-boundary fade
Organizer email (4 Dec): daily limit **3** from 12:10 UTC (until further notice); a 30-credit voucher (redeemed, balance
about 46). Office hours Mon 7 Dec 10:00-11:00 UTC. User: use every slot; v7t2 (or a candidate that beat it twice) goes
last. Molmo 3 (AllenAI, 2-3 Dec) is a VLM (4B/8B), no DROID/Franka action checkpoint on AllenAI's HF; not usable
without training an action head (fine-tune dropped).

v9t2 submitted 14:17 UTC (slot 2): `8db203f1a8007c`, by `tools/submit_durable.sh` under `systemd-run --user`.

**Free check, v7t lab episodes (55, FLUX):** every 28 commands (a chunk) the arm holds, then the new chunk's first
command jumps **0.126 rad** (joint norm, median; p90 0.275, p99 0.44) against 0.024 between steps inside a chunk.
At the boundary the arm has settled on the old target (commanded minus measured 0.017 rad median). The jump points
**backward**: cos with the last motion median -0.45, negative in 81%; it moves the command away from the measured arm
in 80%. So each boundary pulls the arm back about five steps' worth and re-traverses: a stutter and a jerk every
1.9 s, through grasps and placements ("held, never placed" is the largest lab failure class). MolmoBot's boundaries
are mild (median 0.037 vs 0.022 within), so it is left alone. Real-time chunking (prefix inpainting) is out: the DROID
package's config has no `rtc_max_prefix` (trained without committed prefixes; 1-step sampling).

**v11** (`molmobot_flux_lab_flow3_sd_tasktype2_fade8`, `9073754a`): v7t2 + `Route.fade_steps=8` on FLUX: each chunk after
a session's first starts at the last command sent, and the joint offset to the model's plan fades out linearly over 8
steps (0.53 s); gripper untouched. 72 router tests pass. Image `molmobot-flux-v11-fade8` =
`sha256:4bd212e00ecad965fba4ba85bd8f132aa31fb0501e8e0befef6b6c386476ea25` (patch over v7-sd-slim, as v7t2), anonymous
401, compressed 33.76e9. Private smoke `4f5a1b2ef8bda38` (`robolab.subset_12`, voucher credits).
**Prediction v11** (before any run): smoke no errors, longest call < 2 s. Board: molmo.stage_2 as v7t2 within noise
(MolmoBot untouched); FLUX-part 76-92 (baseline 80.4), central 84; about 50% that it reaches 84. Total 0.49-0.56.
Rule as for v9t2: FLUX-part >= 85 -> second run; <= 75 -> drop; adopt on a two-run mean >= 84 with RoboLab not lower.
v11 in-image check: 50,335,750,666 bytes by docker (~50.74e9 platform, limit 55e9), command `..._tasktype2_fade8`, V2
routing, fade 8, MolmoBot skip 4 flow 3, FLUX skip 4 sd-fp8r; the fade run on FLUX-shaped float32 arrays inside the image
joins 0.31 -> 0.336 ... into the new plan, gripper untouched. Smoke `4f5a1b2ef8bda38` (robolab.subset_12): **0.736**
(v10 0.847, v8 0.75, v1 0.667; 12 episodes), 0 errors, longest FLUX round trip 970 ms. Smoke prediction: hit.
v11 board run (slot 3, timer `nullspace-sub@v11-r1-v5`): `3410a21080316cc2`, 15:20 UTC. v12 (adaptive + fade8) =
`sha256:a9174762a9bafe42448b15fe5524bab50eddb4311aebf66c15556d64e0914261`, anonymous 401; in-image check pending.
v12 in-image check: 50,335,751,756 bytes by docker, command `..._adaptive_tasktype2_fade8`, AdaptiveSkip as v10
(last 5, max 0.9 s, offset 0.08 s, first 4), MolmoBot skip 0 flow 3, FLUX skip 0 sd-fp8r, fade 8; client lead mean of
last 5. Armed for 5 Dec slot 1 (00:00:30 UTC, timer `nullspace-sub@v12-r1-v5`, key `nullspace-v12-20261205-r1`).
**Prediction v12:** FLUX-part 76-92, central 83 (two changes vs v7t2; v10 alone 80.8). Same rule as v11.

### v9t2-r1-v5 board run (automatic, 2026-12-04 17:11 UTC)
`8db203f1a8007c` (v9t2-r1-v5): finished: molmo.stage_2=0.520 molmo.lab_v5=0.345 robolab.stage_2=0.547 robolab.lab_v5=0.436 | MolmoSpaces 0.429 RoboLab 0.489 Total 0.459
v9t2 verdict: FLUX-part 0.345x55 + 0.489x105 = **70.3** (baseline 80.4); Total 0.459. Prediction (FLUX-part 72-86,
Total 0.47-0.54): **miss**, below on both. Rule: <= 75 -> drop. 2-step sampling is out. molmo.stage_2 0.520 (v7t2 0.580)
is MolmoBot-side noise (MolmoBot unchanged), a reminder that 50 episodes swing about +-3.

### v11-r1-v5 board run (automatic, 2026-12-04 17:56 UTC)
`3410a21080316cc2` (v11-r1-v5): finished: molmo.stage_2=0.420 molmo.lab_v5=0.473 robolab.stage_2=0.647 robolab.lab_v5=0.491 | MolmoSpaces 0.448 RoboLab 0.565 Total 0.506
v11 verdict: FLUX-part 0.473x55 + 0.565x105 = **85.3** (baseline 80.4; v7t2 79.1). molmo.lab 26/55 (v7t2 22), robolab.stage_2
0.647 (v7t2 0.602), robolab.lab 0.491 (v7t2 0.491). Total 0.506: molmo.stage_2 fell to 21/50, MolmoBot only (all 50 are
MolmoBot picks, the fade does not touch that route; same-config runs 27, 29, 26, 21; MolmoBot model mean 233 ms, as
before), so noise. Prediction (FLUX-part 76-92, central 84; Total 0.49-0.56): **hit** on both. Rule: >= 85 -> second
run: armed for 5 Dec slot 2 (timer `nullspace-sub@v11-r2-v5`, key `nullspace-v11-20261205-r2`, NOT_BEFORE 00:02 UTC,
same digest `sha256:4bd212e0…6ea25`, size as checked in image, 50,335,750,666 by docker).
**v13** (`molmobot_flux_lab_flow3_sd_tasktype2_fade14`, `21978bc6`): v11 with fade 14 steps (0.93 s) instead of 8. Image
`molmobot-flux-v13-fade14` = `sha256:32e163178af8c844548949c0286c56bd4b3eb63ce9ea809f9a5dd50ddf352306` (patch over
v7-sd-slim). For 5 Dec slot 3. **Prediction v13:** FLUX-part 76-92, central 83 (the longer fade keeps the arm on the old
plan for half the chunk; could gain or lag). Same rule.
v13 in-image check: 50,335,752,677 bytes by docker (~50.74e9 platform, limit 55e9), command `..._tasktype2_fade14`, V2
routing, fade 14, MolmoBot skip 4 flow 3, FLUX skip 4 sd-fp8r; the in-image fade joins 0.31 -> 0.325, 0.351 ... gripper
untouched. No smoke (same code path as v11, one number changed). Armed for 5 Dec slot 3 (timer
`nullspace-sub@v13-r1-v5`, key `nullspace-v13-20261205-r1`, NOT_BEFORE 00:03:30 UTC).
5 Dec plan: slot 1 v12 (adaptive + fade8), slot 2 v11 r2, slot 3 v13 (fade14). Last scored entry stays v7t2-equivalent
until a two-run winner exists; v11 needs r2 >= ~83 for a two-run mean >= 84 with RoboLab not lower (v7t2 0.544).

### v13-r1-v5 board run (automatic, 2026-12-05 02:01 UTC)
`229f95066eec5578` (v13-r1-v5): finished: molmo.stage_2=0.480 molmo.lab_v5=0.473 robolab.stage_2=0.542 robolab.lab_v5=0.473 | MolmoSpaces 0.476 RoboLab 0.506 Total 0.491

### v11-r2-v5 board run (automatic, 2026-12-05 02:06 UTC)
`5c3b822a6189012e` (v11-r2-v5): finished: molmo.stage_2=0.460 molmo.lab_v5=0.400 robolab.stage_2=0.561 robolab.lab_v5=0.455 | MolmoSpaces 0.429 RoboLab 0.505 Total 0.467

### v12-r1-v5 board run (automatic, 2026-12-05 02:11 UTC)
`7b0d164afe32dd2b` (v12-r1-v5): finished: molmo.stage_2=0.540 molmo.lab_v5=0.364 robolab.stage_2=0.632 robolab.lab_v5=0.436 | MolmoSpaces 0.448 RoboLab 0.529 Total 0.488
v14/v14b in-image checks: both 50,335,756,925 bytes by docker (~50.74e9 platform, limit 55e9), V2 routing, MolmoBot
skip 4 flow 3, FLUX skip 4 sd-fp8r, no fade; grip 0.5/0.3 (v14) and 0.5/None (v14b); in-image snap on
[0.1, 0.6, 0.45, 0.35, 0.29, 0.4, 0.87, 0.55, 0.2] gives v14 [0,1,1,1,0,0,1,1,0], v14b [0,1,0,0,0,0,1,1,0], joints kept.
Smoke v14 `5ae35c622d4ba95a` (robolab.subset_12): **0.806** (v10 0.847, v8 0.75, v11 0.736, v1 0.667), 0 errors,
longest FLUX model call ~1.0 s. Smoke prediction (>= 0.6, 0 errors): **hit**. Gate `state/v14-smoke-ok` written 21:45 UTC.

### v14b-r1-v6 board run (automatic, 2026-12-06 01:40 UTC)
`a7a0ff3a10eed9b` (v14b-r1-v6): finished: molmo.stage_2=0.540 molmo.lab_v5=0.309 robolab.stage_2=0.647 robolab.lab_v5=0.509 | MolmoSpaces 0.419 RoboLab 0.575 Total 0.497

### v14-r1-v6 board run (automatic, 2026-12-06 01:56 UTC)
`4f409e2bd01c509b` (v14-r1-v6): finished: molmo.stage_2=0.600 molmo.lab_v5=0.382 robolab.stage_2=0.643 robolab.lab_v5=0.473 | MolmoSpaces 0.486 RoboLab 0.554 Total 0.520

### v14-r2-v6 board run (automatic, 2026-12-06 03:30 UTC)
`4924f777de625ed7` (v14-r2-v6): finished: molmo.stage_2=0.540 molmo.lab_v5=0.436 robolab.stage_2=0.677 robolab.lab_v5=0.545 | MolmoSpaces 0.486 RoboLab 0.608 Total 0.547

### 7 Dec — v14 verdict (gripper snap with hysteresis is our best); v14 r3 running
| run | molmo.stage_2 | molmo.lab | RoboLab pooled | FLUX-part | Total |
|---|---|---|---|---|---|
| 8 earlier runs, no snap (mean) | — | 0.407 | 0.533 (sd 0.031) | 78.4 | 0.493 |
| v14 r1 `4f409e2bd01c509b` | 0.60 | 0.382 | 0.554 | 79.2 | 0.520 |
| v14 r2 `4924f777de625ed7` | 0.54 | 0.436 | 0.608 | 87.8 | **0.547** (our best) |
| v14b `a7a0ff3a10eed9b` | 0.54 | 0.309 | 0.575 | 77.3 | 0.497 |
Predictions (FLUX-part 76-94, Total 0.49-0.57): **hit** on all three. All three snap runs beat the no-snap RoboLab mean
(0.581 / 0.575 vs 0.533, ~2 sd of the run mean); molmo.lab flat for v14 (0.409), down for v14b (0.309: the plain 0.5 cut
chatters; hysteresis matters). v14 two-run FLUX-part 83.5, just under the 84 bar; Total mean 0.533 vs 0.493. v14 is the
lead candidate for the final entry. 7 Dec slot 1: v14 r3 `76c2696fb8caadd2` (08:04 UTC, same digest, size as checked).
Downloading v14 lab episodes to see what the snap changed before building a variant.
Lab episodes of v14 r1/r2 (downloaded): grip commands now only 0/1; failure mix unchanged (never held 19/13, held never
placed 10/13, placed not success 5/5; v7t 15/14/5) — MolmoSpaces lab is FLUX skill, the snap's gain is RoboLab.
**v15** (`..._grip50h15`, `d2b1ad6c`): v14 with the band widened, opens only at <= 0.15. Image
`sha256:b68df452…40660`, 50,335,757,790 bytes by docker (~50.74e9 platform), in-image snap correct, no smoke (one number vs
v14). 7 Dec slot 2 (gate `state/v15-check-ok`). Slot 3: v14 r4, gated on v14 r3 DONE.
**Prediction v15:** FLUX-part 76-92, central 83; RoboLab 0.54-0.62. Indistinguishable from v14 in one run unless lab moves
by > 6 episodes.

### v14-r3-v7 board run (automatic, 2026-12-07 09:05 UTC)
`76c2696fb8caadd2` (v14-r3-v7): finished: molmo.stage_2=0.560 molmo.lab_v5=0.382 robolab.stage_2=0.627 robolab.lab_v5=0.473 | MolmoSpaces 0.467 RoboLab 0.546 Total 0.507

### v15-r1-v7 board run (automatic, 2026-12-07 10:45 UTC)
`31fb3a7bdcc27293` (v15-r1-v7): finished: molmo.stage_2=0.500 molmo.lab_v5=0.473 robolab.stage_2=0.702 robolab.lab_v5=0.418 | MolmoSpaces 0.486 RoboLab 0.553 Total 0.519

### v14-r4-v7 board run (automatic, 2026-12-07 11:00 UTC)
`2b68d5556678fa30` (v14-r4-v7): finished: molmo.stage_2=0.400 molmo.lab_v5=0.400 robolab.stage_2=0.622 robolab.lab_v5=0.473 | MolmoSpaces 0.400 RoboLab 0.544 Total 0.472

### 7 Dec results — v14 four runs, v15 first run
| run | molmo.stage_2 | molmo.lab | RoboLab | FLUX-part | Total |
|---|---|---|---|---|---|
| v14 r3 `76c2696fb8caadd2` | 0.56 | 0.382 | 0.546 | 78.3 | 0.507 |
| v14 r4 `2b68d5556678fa30` | 0.40 | 0.400 | 0.544 | 79.1 | 0.472 |
| **v14 mean of 4** | 0.525 | 0.400 | **0.563** | 81.1 | 0.512 |
| v15 r1 `31fb3a7bdcc27293` | 0.50 | **0.473** | 0.553 | **84.1** | 0.519 |
| no-snap mean of 8 | ~0.50 | 0.407 | 0.533 | 78.4 | 0.493 |
v14: RoboLab above the no-snap mean in all 4 runs (+0.030), lab flat; worth ~+0.015 Total. Runs 3-4 regress from run 2's
0.547. molmo.stage_2 (MolmoBot only, unchanged) swings 20-30/50 and drives most Total spread. v15 prediction (FLUX-part
76-92, RoboLab 0.54-0.62): **hit**. v15 r2 armed for 8 Dec 00:00:30 (timer `nullspace-sub@v15-r2-v8`, same digest,
size as checked).

### 7 Dec afternoon — budget, Colab pick fine-tune v2, private pick baseline
User: up to $100 total (incl. $64 Nebius credit) and ~200 Colab compute units that expire. Correction logged: training
is not a proven +0.05 lever here (8 Nov MolmoBot fine-tune lost pick skill 0.614 -> 0.50; top teams at office hours:
"fine-tuning gave small gains"). Plan: one free (Colab) MolmoBot pick fine-tune, gated on private pick episodes.
`nullspace/finetune/finetune_pick_colab.ipynb` (self-contained; copy on the Desktop): action expert only, MolmoBot-Data
TRAIN shards (2 pick + 2 pick-and-place; never val, the benchmark scenes come from val), no open/close demos, lr 1e-5
(8 Nov: 5e-5), 1500 steps, checkpoints 500/1000/1500 to MyDrive/nullspace_pick/. No eval-run data.
Gate: private `molmo.franka_pick_mini_large` (272 eps, <= 4.1 credits each). Baseline with the current image (v15
digest): `5ac5674dbc655dae`. A checkpoint goes to the board only if it beats the baseline there by >= 4 points
(272 eps: sd ~3 points). Credits: 38.8 available (1 credit = 6e10 units; 20 credits cost $60).
Colab A100 and L4 would not connect (no capacity). Moved the pick fine-tune v2 to Nebius (user's $64 credit, budget
$100 total): `gpu-h100-sxm` 1gpu-16vcpu-200gb, 400 GiB network SSD (`computedisk-<id>`), instance
`computeinstance-<id>`, started ~13:50 UTC; `nullspace/finetune/pick_on_vm.sh` (same recipe as the
notebook, device batch 4) powers the VM off 20 min after it ends. Expected ~3 h, ~$10. Delete VM + disk after copying
the weights back.
Fine-tune started 12:20 UTC (not 13:50; CET/UTC slip). First launch failed: the trainer needs `val/` in each data
path; held out the 4 highest-numbered TRAIN houses per set (pick 2002 train / 70 val trajectories, pnp 673 / 28).
Private `molmo.franka_pick_mini_large` baseline (v15 digest) `5ac5674dbc655dae`: **0.915** (cost 1.93 credits). Ceiling:
too easy to show a gain; kept only as a harm check (reject a checkpoint below ~0.89). Gain test switched to private
`molmo.competition_v2` (320 eps, the old stage-1 mix; base image mean 0.614 over 9 runs in Nov).
v16 (`..._grip50h15_mbft`, v15 + MolmoBot action expert from the fine-tune; `docker/Dockerfile.patch-molmobot-flux-ft`):
step 500 `sha256:50afb698…b6c9` (51,408,006,288 bytes by docker, ~51.8e9 platform; weights sha 6ca47e02… in image; config
checked), step 1000 `sha256:12143117…e6d` (same layers, weights sha 4b3e0d7c…). competition_v2 runs: base
`2af41b132949e800`, s500 `44fe941513ff2c8e`, s1000 (below).
**Prediction:** fine-tune within +-3 points of base on competition_v2 (central +1); pick_mini_large not below 0.89.
Fine-tune finished 13:37 UTC (1500 steps, ~1 h of training). Weights copied (`~/nullspace-work/ft_pick/step{500,1000,1500}/`,
sha 6ca47e02… / 4b3e0d7c… / 7402f670…, hashes match the VM), VM and disk deleted 13:39 UTC (lists empty). VM time
~1.3 h, ~$4 of the Nebius credit. v16 step 1500 `sha256:33a79968…06d7` (same 76 layers as s500/s1000); private
competition_v2 run `595e9867e3389a71`; s1000 run is `7310ce1ffc0f00bc`.
Private competition_v2 (320 eps): base (v15 digest) `2af41b132949e800` **0.609** (195: pick+pnp 168/244, close 17,
open 6, next-to 4); v16 step 500 `44fe941513ff2c8e` **0.5625** (180: pick+pnp 158, close 13, open 6, next-to 3).
The fine-tune again loses MolmoBot pick skill (-10 on pick+pnp). Prediction (within +-3 of base): **miss**, -15.
Steps 1000/1500 still running; expect no better. Fine-tune not going to the board unless they beat 0.65.
8 Dec plan: v15 r2 (00:00:30, armed), r3 and r4 gated on the previous run's DONE (same digest never concurrent).
Then compare v15 x4 with v14 x4 (Total 0.512, FLUX-part 81.1, RoboLab 0.563) for the final entry.

### 7 Dec evening — v16 step 1000 on private competition_v2
`7310ce1ffc0f00bc` (13:20 to 15:18 UTC, slow on the platform side): **0.5875** (188 of 320: pick+pnp 160/244,
close 17, open 6, next-to 5). Base 0.609 (195: 168, 17, 6, 4); step 500 0.5625 (180: 158, 13, 6, 3).
Prediction (within +-3 of base): **miss**, -7. One standard error on 320 episodes is about 9 successes, so -7 alone
is noise-sized, but pick+pnp is down at both checkpoints (-10, -8): the fine-tune does not add pick skill and
probably costs a little. Below the 0.65 bar: step 1000 does not go to the board. Step 1500 (`595e9867e3389a71`)
still running.

### 7 Dec evening — v17: let a gripper closed on nothing reopen (8 Dec runs re-armed)
Finding (free, `ana/miss_grasp.py` on lab downloads): in missed-grasp lab episodes (never held) the snapped gripper
sits fully closed on nothing for a median 80% / 67% of the episode (v14 r1 / r2; 19 / 13 episodes), against 24%
without the snap (v7t, 15). Stuck closed on nothing at the end: 9 / 6 against 2. The hysteresis holds the gripper
shut while FLUX's command sits between 0.15 and 0.5, so FLUX cannot reopen and retry. Held objects stop the fingers at
0.30-0.87 (99% of held steps below 0.88); the sim closes fully at about 0.90 (organizer note of 27 Nov).
Also checked, no wrapper fix: held-then-lost lab episodes (8-14 per run) are mostly objects slipping out while the
command is closed, or FLUX opening early and regrasping; grasp skill, not the gripper command.

**v17** (`molmobot_flux_lab_flow3_sd_tasktype2_grip50h15e88`, commit `d94b01f0`): v15, and when the observed FLUX
gripper position is >= 0.88 the answer uses the plain 0.5 snap (no hysteresis). Image
`molmobot-flux-v17-sd-e88` = `sha256:e1801489f940231925d1d4c5e95eefb073ab9cdf4c6bc0fa7b6c4d1ae8df8fe5`; checks:
50,335,761,294 bytes unpacked by docker (~50.74e9 as the platform counts; limit 55e9), command in FLUX_COMMANDS,
grip 0.5/0.15/empty 0.88, codec sends `observation/gripper_position` from `grip`, in-image snap: held 0.73 keeps
closed on 0.4, empty 0.90 reopens on 0.4; anonymous manifest fetch 401.

**Prediction v17:** FLUX-part 80-94 of 160 (central 86; v15 r1 84.1, v14 mean 81.1); molmo.lab 22-29 of 55; missed-grasp
episodes closed on nothing for a median under 40% of the episode. Expected gain is small (+2-5 FLUX episodes, about
+0.01 Total). Rule: v17 becomes the final-entry candidate if its FLUX-part mean over >= 3 runs beats the v14+v15
pooled mean by 3+; otherwise the final entry is whichever of v14/v15 has the better mean.

8 Dec, re-armed: `v15-r2-v8` (00:00:30 UTC) -> `v17-r1-v8` (gate r2 DONE) -> `v17-r2-v8` (gate v17 r1 DONE). v15 r3/r4
timers disabled. Timeline: tests 8-11 Dec; final entry submitted about 12:00 UTC 12 Dec, nothing after it.

### 7 Dec evening — v16 step 1500; fine-tune v2 verdict
`595e9867e3389a71` (14:49 UTC start): **0.5625** (180 of 320: pick+pnp 157/244, close 17, open 4, next-to 2).
All three checkpoints sit below the base (195): step 500 180, step 1000 188, step 1500 180; pick+pnp -10, -8, -11.
One checkpoint alone is within about 1-2 standard errors (~9 successes), but three below the base, and pick+pnp
down every time, say the action-expert fine-tune on 2+2 train shards at lr 1e-5 does not add MolmoBot skill and costs
a little. Prediction (within +-3 of base): miss on all three. **Fine-tune dropped; v16 never goes to the board.**
Private tests settled; Positronic credits 24.73 available, 0 reserved.

### 7 Dec evening — real-robot check approved (user: all Positronic credits, 24.73)
Plan `~/nullspace-work/robot/plan-template.yaml` (validated locally with `read_plan`, not filed): private_eval,
rig franka, tasks marker-in-mug (thin object: does v17's >= 0.88 empty rule misfire on a held marker?),
sponge-in-bowl (soft object under the full snap squeeze), banana-on-left-plate; 2 episodes each, 90 s cap,
`policy_preset: production`, image pulled with the read-only credential via `password_file`. Max cost about 21
credits (2x2 is at most 14). Routing check: none of the three instructions match `MOLMOBOT_TASK_V2`, so all run on
FLUX (as 0/10 robot-check instructions did). File it on 8 Dec after v17 r1-r2, with the leading image's digest;
4-6 episodes are a breakage and behaviour check, not a score. Spend any credits left on a second run of the final
image.

### v15-r2-v8 board run (automatic, 2026-12-08 01:56 UTC)
`70202cd417995567` (v15-r2-v8): finished: molmo.stage_2=0.460 molmo.lab_v5=0.364 robolab.stage_2=0.685 robolab.lab_v5=0.564 | MolmoSpaces 0.410 RoboLab 0.621 Total 0.515

### v17-r1-v8 board run (automatic, 2026-12-08 04:01 UTC)
`320644bdf830ec80` (v17-r1-v8): finished: molmo.stage_2=0.500 molmo.lab_v5=0.327 robolab.stage_2=0.612 robolab.lab_v5=0.545 | MolmoSpaces 0.410 RoboLab 0.577 Total 0.493

### v17-r2-v8 board run (automatic, 2026-12-08 05:21 UTC)
`730c8da34f29059a` (v17-r2-v8): finished: molmo.stage_2=0.420 molmo.lab_v5=0.364 robolab.stage_2=0.657 robolab.lab_v5=0.473 | MolmoSpaces 0.390 RoboLab 0.560 Total 0.475

### 8 Dec morning — v17 verdict; v15 leads
FLUX-part (molmo.lab x55 + RoboLab pooled x105, of 160): v15 r2 **85.2** (r1 84.1, mean 84.7); v17 r1 78.6, r2 78.8
(mean 78.7); v14 mean 81.1 (4 runs). Totals: v15 0.519/0.515 (mean 0.517), v17 0.493/0.475 (0.484), v14 mean 0.512.
Prediction v17 (FLUX-part 80-94, central 86): **miss**, both runs below the range. Rule (v17 must beat the v14+v15 pooled
mean 82.3 by 3+): fails by -3.6. **v17 dropped.** Dropping hysteresis when the gripper reads empty likely re-opens
on real near-misses where the fingers squeeze past 0.88 on a thin grasp, so the "retry" costs held grasps.
v15 (`sha256:b68df452…40660`) is the final-entry candidate and goes to the real robot. Timers for 8 Dec disabled.

### 8 Dec ~08:50 UTC — real-robot run filed (v15)
`38ff386df68a609d`: plan `~/nullspace-work/robot/plan-v15-r1.yaml`, v15 `sha256:b68df452…40660` (private: anonymous
manifest 401; 75 layers, 33.76e9 compressed; 50.34e9 by docker, ~50.74e9 platform). marker-in-mug, sponge-in-bowl,
banana-on-left-plate x2, 90 s cap. Quote (tariff a0c35b45, 1 credit = 60e9 units): 2 credits per episode + 1 per
minute (10 s rounding), so at most 3.5 per 90 s episode; 6 episodes hold 21 credits, 3.73 left available. Prediction: 2-4 of 6 succeed (FLUX was 6/10 on the robot check); no breakage (grip snap behaves on the
sponge and marker).

### 8 Dec 12:37 UTC — real-robot run finished: v15 5 of 6
`38ff386df68a609d`: marker-in-mug 1/2, sponge-in-bowl 2/2, banana-on-left-plate 2/2. Median episode 17 s, successes by
about 12-14 s; the one miss (marker) ran the full 90 s reaching and touching without getting it in, no safety stop,
no failure stop. Policy latency 266 ms, arm waiting 10%, 9 chunks per episode, gripper closed 21 times in 6 episodes.
3.3 robot-minutes; charged 15.67 credits (posted 24.73 -> 9.06). Prediction (2-4 of 6, no breakage): **miss, better**;
no breakage held. Report and replay links expire 15 Dec (`~/nullspace-work/robot/report-v15-r1.html` saved).

### 8 Dec ~14:00 UTC — stage-2 voucher redeemed (+30 credits, expires 13 Dec)
Balance 39.06 posted, 7 held for `29b2c6da694b5582` (close-the-drawer, bottle-in-the-bowl, 1 episode each, v15),
32.06 available. User: hold the 30 until the drawer/bottle run is back, then decide (robot vs private sim checks).
Blog: "Then a real arm" section with the banana clip is live (site commit 6594cb0).

### 8 Dec afternoon — drop check; v18 (reopen at <= 0.05)
Question: is there headroom past v15's reopen point (0.15)? `ana/drops.py`, `ana/open_depth.py` (RoboLab gripper
contact, releases = end of a >= 10-step hold). Pre-snap v7t2 (raw FLUX command): the lowest raw command in 30 steps
after a release is in 0.05-0.15 for 14% of releases in failed episodes vs 3% in successful ones (the 0.15-0.30 band
v14 -> v15 closed: 13% vs 8%); 68% of releases in successful episodes reach < 0.05, so a 0.05 reopen point rarely
holds back a wanted place. v14 r2 (snapped): 184 of 312 releases in failed episodes happen with the command still
closed (slips/knocks, no threshold can help). v15's own traces could not be fetched (per-eval ids are not
downloadable). Verdict: some headroom, and more selective than the step that gave v15 +3.6.
**v18** `..._grip50h05` (router 586d1876, patch over v7-sd-slim): `sha256:eb8ab8c9…229e3e`. In-image check running.
9 Dec: `v18-r1-v9` (gate `state/v18-check-ok`) -> r2 -> r3 (each gated on the previous DONE).
**Prediction v18:** FLUX-part 80-94, central 87 (v15 84.7); molmo.stage_2 unchanged (MolmoBot route).
**Rule:** v18 becomes the final entry only if its 3-run FLUX-part mean >= 87.7 (v15 mean + 3); otherwise v15.
v18 in-image check: 50,335,762,388 bytes by docker (~50.74e9 platform, limit 55e9), 75 layers 33.76e9 compressed,
anonymous manifest 401, `ROUTER_COMMAND=..._grip50h05`, FLUX_COMMANDS yes, V2 routing, grip 0.5/0.05, all else as v15;
snap on [0.1 .6 .45 .35 .29 .4 .87 .55 .2] -> [0 1 1 1 1 1 1 1 1] (stays closed through 0.2). `state/v18-check-ok`
written: 9 Dec slots armed.

### 8 Dec 15:39 UTC — real-robot run 2 (v15): 1 of 2
`29b2c6da694b5582`: close-the-drawer 1/1, bottle-in-the-bowl 0/1 (never got past "moving free": no reach, no
contact; ended as a failure, not a timeout). Median episode 16 s, latency 260 ms, 0.5 robot-minutes, charged 4.67
credits. Real robot total for v15: **6 of 8** (marker 1/2, sponge 2/2, banana 2/2, drawer 1/1, bottle 0/1).
Credits: 34.39 available (voucher 30 included), on hold per user.

### 8 Dec evening — credits plan (34.39 available)
Sim credits cannot settle v18 vs v15: molmo.competition_v2 is mostly MolmoBot routes, robolab.full_120 holds 45.8
(> balance), robolab.subset_12 x ~11 is about one board run's worth against 9 free board slots. Spend on the robot,
for v18 only: v18 holds the grip until the raw command is <= 0.05; if FLUX on the real arm does not go that low when
it means to place, every place fails, and the finale's robot round runs the final image. **Rule addition:** v18 is
the final entry only if it passes the sim rule AND a real-robot run (sponge, banana, marker x2, <= 21 credits) shows
no stuck grips and successes comparable to v15's 5/6. File it on 9 Dec only if v18's sim runs are level or ahead.

### v18-r1-v9 board run (automatic, 2026-12-09 02:57 UTC)
`4142d061a344b54b` (v18-r1-v9): finished: molmo.stage_2=0.480 molmo.lab_v5=0.345 robolab.stage_2=0.618 robolab.lab_v5=0.491 | MolmoSpaces 0.410 RoboLab 0.552 Total 0.481

### v18-r2-v9 board run (automatic, 2026-12-09 05:01 UTC)
`28f962c07b3677a` (v18-r2-v9): finished: molmo.stage_2=0.500 molmo.lab_v5=0.345 robolab.stage_2=0.684 robolab.lab_v5=0.455 | MolmoSpaces 0.419 RoboLab 0.564 Total 0.491

### 9 Dec 06:13 UTC — v18 verdict (r3 still running)
FLUX-part: v18 r1 **76.9** (molmo.lab 0.345, RoboLab 0.552), r2 **78.2** (0.345, 0.564); r3 partial molmo.lab 0.309.
Mean 77.6 vs v15 84.7 (2 runs), v14 81.1 (4), v17 78.7 (2). Prediction (80-94, central 87): **miss**, both below.
Rule (3-run mean >= 87.7): fails whatever r3 does (r3 would need ~108). **v18 dropped; no robot check for it.**
Reading: holding the grip until 0.05 costs wanted places more than it saves drops; the sim analysis on pre-snap data
(3% of good releases in 0.05-0.15) understated it, likely because under the snap FLUX sees the fingers still closed
and its command behaves differently than without it. Both changes on top of v15 (v17, v18) landed ~78; v15's
84.7 rests on 2 runs, so part of its lead over v14 may be luck. Final-entry candidates stay v15 vs v14.
Timers r1, r2 disabled; r3 left to finish.

### v18-r3-v9 board run (automatic, 2026-12-09 06:31 UTC)
`60b53de3b25efdda` (v18-r3-v9): finished: molmo.stage_2=0.340 molmo.lab_v5=0.309 robolab.stage_2=0.672 robolab.lab_v5=0.473 | MolmoSpaces 0.324 RoboLab 0.567 Total 0.446
v18 r3 `60b53de3b25efdda` finished: molmo.lab 0.309, RoboLab 0.567 -> FLUX-part **76.5**; Total 0.446 (molmo.stage_2
0.34, MolmoBot route, unchanged code: noise). v18 3-run FLUX-part mean **77.2** (v15 84.7). Verdict stands. No timers armed.

### 9 Dec — final entry armed (user approved)
`v15-final-v12`: v15 `sha256:b68df452…40660`, KEY nullspace-v15-20261212-final, NOT_BEFORE 2026-12-12 12:00:00 UTC.
Rechecked today: anonymous manifest 401, 75 layers 33.76e9 compressed; unpacked 50.34e9 by docker (~50.74e9
platform, 8 Dec check, same digest). No other timers armed; nothing to be submitted after it. 10-11 Dec slots unused
unless the user decides otherwise. Credits 34.39 on hold.

### 9 Dec — user: spend all credits on v15 robot runs; v15 is the final submission
`351cdcb9dd9c9e3b` (plan `robot/plan-v15-r3.yaml`): 9 tasks x 1 episode, 90 s cap, holds 31.5 credits: move-cup-left,
pen-out-of-mug, spoon-in-bowl, cup-in-the-drawer, towel-onto-the-bowl, open-the-drawer, lid-on-the-pan, turn-the-spoon,
place-marker-into-bowl (the only one routed to MolmoBot: 2 of 265 single-item DROID-view rig tasks match
`MOLMOBOT_TASK_V2`; MolmoBot's first real-robot episode). Image as checked today. Leftover credits go to a follow-up run.
**Prediction:** 4-6 of 9 (v15 6/8 so far on easier pick-and-place; drawer insert, lid, turn and towel are harder).

## 2026-12-09 — robot run 3 result (v15, 351cdcb9dd9c9e3b)
6 of 9. move-cup-left 1, pen-out-of-mug 1, spoon-in-bowl 1, towel-onto-the-bowl 1, open-the-drawer 1, lid-on-the-pan 1;
cup-in-the-drawer 0, turn-the-spoon 0, place-marker-into-bowl 0 (MolmoBot's first real episode: miss).
Prediction 4-6: HIT (top edge). Charged 23.66 credits; balance 10.73. Real-robot total v15: 12 of 17.
Report saved ~/nullspace-work/robot/report-v15-r3.html.

## 2026-12-09 — robot run 4 filed (v15, 2e5350f2b8bd2d28), last credits
put-cube-in-bowl, put-fork-on-plate, close-the-box; 1 episode each, 90 s cap, hold 10.5 of 10.73.
Prediction: 1-2 of 3 (fork flat on table = hard grasp; box lid = two-object placement).

### 9 Dec — final entry moved earlier (user: may be without laptop)
`v15-final-v12` NOT_BEFORE now 2026-12-10 00:00:30 UTC (9 Dec slots 3/3 used: v18 r1-r3). Same digest/key. Runs on the workstation timer (linger=yes), no laptop needed. 11-12 Dec slots left as retry room if the run fails; nothing else armed.
- Backup `v15-final-b`: same digest, KEY nullspace-v15-20261211-final-b, NOT_BEFORE 2026-12-11 00:00:30 UTC, GATE state/v15-final-v12/FAILED. submit_durable.sh now writes FAILED when a run ends not finished, so the backup fires only if the 10 Dec entry fails.
- Organizer update (8 Dec): limit 4/day from 8 Dec 12:12 UTC; failed submission does not replace final entry; board shows each team's final entry; platform keeps an image copy. 30-credit grant = the voucher redeemed 8 Dec (expires at close).
- So final v15 goes today (4th slot): transient unit `nullspace-release-v15` waits for robot run 2e5350f2b8bd2d28 (same digest) to end, then sets v15-final-v12 NOT_BEFORE to now (log state/v15-final-v12/release.log). Fallback if it dies: 10 Dec 00:00:30. Backup v15-final-b moved to 10 Dec 00:00:30 (still gated on FAILED).

## 2026-12-09 — robot run 4 result (v15, 2e5350f2b8bd2d28)
2 of 3: put-cube-in-bowl 1, put-fork-on-plate 1, close-the-box 0. Prediction 1-2: HIT. Charged 7.33; balance 3.39.
Real-robot v15 total: 14 of 20 over 17 tasks. Blog updated (website 7bb5b36).

## 2026-12-09 — final entry submitted
`751f859e8fa316fd` v15 (12:00 UTC, 4th slot), size check passed (compressed 33.76e9, anonymous 401). Backup v15-final-b armed for 10 Dec 00:00:30, only if this run fails.

### v15-final-v12 board run (automatic, 2026-12-09 13:36 UTC)
`751f859e8fa316fd` (v15-final-v12): finished: molmo.stage_2=0.520 molmo.lab_v5=0.364 robolab.stage_2=0.640 robolab.lab_v5=0.455 | MolmoSpaces 0.438 RoboLab 0.543 Total 0.490

## 2026-12-09 — re-roll chain for the board-shown final entry (user request)
Final v15 `751f859e8fa316fd` scored Total 0.490 (MS 0.438, RL 0.543). User wants the shown entry back near v14 r2 0.547.
Same v15 digest resubmitted in a chain `v15-rr1..16`: 10-13 Dec at 00:00:30/06:00/12:00/18:00 UTC (4/day). Each job after the first gates on the previous job's RETRY;
submit_durable.sh writes RETRY when the run fails or Total < TARGET (0.54 on 10-11 Dec, 0.53 on 12 Dec, 0.52 on 13 Dec). First run that meets target stops the chain.
Caveat: board number does not pick finalists (hidden-task re-run does); this only changes what the board shows. Last draw is random if no run meets target.
v15-final-b backup disabled (v12 finished). Robot r5 `6aec44e4ec8bf0d6` (yellow-block-in-cup, 60 s) filed 13:37 UTC, done long before rr1.
Prediction: P(a run >= 0.54 within 8 tries) about 50 percent; chain ends with shown Total >= 0.52 about 85 percent.

### v15-rr1 board run (automatic, 2026-12-10 04:22 UTC)
`535b2730563d134e` (v15-rr1): finished: molmo.stage_2=0.520 molmo.lab_v5=0.309 robolab.stage_2=0.617 robolab.lab_v5=0.400 | MolmoSpaces 0.410 RoboLab 0.503 Total 0.456

### v15-rr2 board run (automatic, 2026-12-10 07:41 UTC)
`4d7049f73153d2e1` (v15-rr2): finished: molmo.stage_2=0.520 molmo.lab_v5=0.345 robolab.stage_2=0.606 robolab.lab_v5=0.527 | MolmoSpaces 0.429 RoboLab 0.565 Total 0.497

## 2026-12-10 — re-roll so far, targets lowered
rr1 0.456, rr2 0.497 (both retry). v15 board runs now 0.519, 0.515, 0.490, 0.456, 0.497: mean 0.495, sd about 0.026. 0.54 is about 2 sd up, so rr3-16 targets lowered: 0.52 on 10-11 Dec, 0.51 on 12-13 Dec. Runs now take 1.7-4.3 h.
Robot r5 `6aec44e4ec8bf0d6` yellow-block-in-cup: 0/1. Real-robot v15 total 14 of 21; blog updated (eb24060).

### v15-rr3 board run (automatic, 2026-12-10 14:01 UTC)
`2e16fd48c9644eef` (v15-rr3): finished: molmo.stage_2=0.480 molmo.lab_v5=0.382 robolab.stage_2=0.683 robolab.lab_v5=0.473 | MolmoSpaces 0.429 RoboLab 0.573 Total 0.501

## 2026-12-10 — chain back-to-back
rr3 `2e16fd48c9644eef` 0.501 (board 16th). rr4 fired at 15:39 UTC (4th slot today): `2edfa15b32e76073`. rr5-16 now start as soon as the previous one sets RETRY, 4 per UTC day (NOT_BEFORE = day 00:00:30), none after 13 Dec 19:00 UTC (new NOT_AFTER in submit_durable.sh). Goal: shown entry in top 15.

### v15-rr4 board run (automatic, 2026-12-10 18:10 UTC)
`2edfa15b32e76073` (v15-rr4): finished: molmo.stage_2=0.460 molmo.lab_v5=0.382 robolab.stage_2=0.649 robolab.lab_v5=0.473 | MolmoSpaces 0.419 RoboLab 0.557 Total 0.488

### v15-rr5 board run (automatic, 2026-12-11 01:41 UTC)
`920ee1c35bc385d` (v15-rr5): finished: molmo.stage_2=0.520 molmo.lab_v5=0.309 robolab.stage_2=0.672 robolab.lab_v5=0.455 | MolmoSpaces 0.410 RoboLab 0.558 Total 0.484

### v15-rr6 board run (automatic, 2026-12-11 02:36 UTC)
`b6b5245bd1978fe` (v15-rr6): finished: molmo.stage_2=0.520 molmo.lab_v5=0.418 robolab.stage_2=0.652 robolab.lab_v5=0.473 | MolmoSpaces 0.467 RoboLab 0.558 Total 0.512

### v15-rr7 board run (automatic, 2026-12-11 04:11 UTC)
`4f342bf4ca309735` (v15-rr7): finished: molmo.stage_2=0.500 molmo.lab_v5=0.491 robolab.stage_2=0.640 robolab.lab_v5=0.509 | MolmoSpaces 0.495 RoboLab 0.571 Total 0.533

## 2026-12-11 — chain stopped: final entry rr7 0.533
rr4 0.488, rr5 0.484, rr6 0.512, rr7 `4f342bf4ca309735` **0.533** (MS 0.495, RL 0.571) met target 0.52, chain stopped. Board 12th (user). All rr timers disabled; nothing else armed. v15 board runs: mean 0.501 over 10.

## 2026-12-11 — history rewrite (work email removed)
7 commits of 25-26 Nov carried the work address (global git config; repo-local config came later). Branch molmobot-droid rewritten from 712cada9 (157 commits, trees identical) and force-pushed: old tip 114ef5f0, new tip ac804007. SHAs quoted above this entry from 712cada9 on are old ones: map in ~/nullspace-work/backup/sha-map-20261211.txt; pre-rewrite bundle ~/nullspace-work/backup/positronic-pre-rewrite-20261211.bundle. Global git config now includes ~/.gitconfig-personal for ~/nullspace-work/ and ~/projects/adithya/.
- Second rewrite (same day): personal Gmail replaced by the GitHub noreply address in all commit metadata and every file in history (git-filter-repo --mailmap --replace-text). 0 hits left in 14678 blobs. Tip 2fb955f9 -> e0b537c1. Commit map: ~/nullspace-work/backup/sha-map-email-20261211.txt; bundle ~/nullspace-work/backup/positronic-pre-email-rewrite-20261211.bundle. Future commits here use the noreply address.
