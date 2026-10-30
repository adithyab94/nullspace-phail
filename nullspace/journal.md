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
| lead4 | requests each chunk 4 steps before the one in play ends, and drops the 4 steps that chunk covers | `116fd788ff9b01fc` | pending |
| flow5 | 5 flow steps instead of 10: each call about half as long | `5bef2a0664f702a5` | pending |

Both images log each episode's inference mean and max, the first measurement of the latency.

## Lessons so far

- **Pick the model trained on the eval's own world.** A stock model trained in the same simulator beat a
  real-robot model by 2×, with no training.
- **Read the harness before tuning the model.** Two reasonable changes lost half the score because inference
  time counts against the episode. A finer action or a faster replan is worth nothing if it costs time.
- **Look at the leader's per-episode results.** Our plan to win was open and close data. The leader's episodes
  showed the gap was elsewhere, and that every failure was a timeout.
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
