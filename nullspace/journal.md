# Lab notebook

The short version of the notebook we kept during the competition, 29 October to 15 December 2026: what we tried, what
we expected, what we got, and what we got wrong. The result files behind the numbers are in [`results/`](results), one
folder per run, named `<submission id>-<label>`.

**Contents:** [Summary](#summary) · [How we tested](#how-we-tested) · [Stage 1](#stage-1-one-simulator) ·
[Stage 2](#stage-2-two-simulators) · [The fine-tunes](#the-fine-tunes) · [The real robot](#the-real-robot) ·
[All stage-2 runs](#all-stage-2-runs) · [Predictions](#predictions) · [Our mistakes](#our-mistakes)

## Summary

| When | Step | Score |
|---|---|---|
| 29 Oct | The organisers' GR00T example, unchanged | 0.225 (stage 1) |
| 30 Oct | MolmoBot-DROID in a wrapper | 0.431 |
| 31 Oct | 5 flow steps, no history frames | 0.600 |
| 4 Nov | Commands at 17.5 Hz: the best stage-1 run of an image that averages 0.61 | 0.650 |
| 16 Nov | FLUX 3 Action alone on the first stage-2 set | 0.407 (stage 2, old set) |
| 25 Nov | Router: MolmoBot and pi0.5 | 0.501 (old set), 0.408 (new set) |
| 28 Nov | Router: MolmoBot and FLUX, one queue per model | 0.475, 0.472 |
| 1 Dec | One-step FLUX | 0.509, 0.488 |
| 3 Dec | Routing on the instruction alone | 0.517 |
| 6 Dec | Gripper snap, reopen at 0.3 (v14) | 0.547, mean of 4 runs 0.512 |
| 7 Dec | Gripper snap, reopen at 0.15 (v15, the final entry) | mean of 10 runs 0.499 |
| 11 Dec | Final entry, the last of those 10 runs | 0.533 |

Three changes clearly moved the score: choosing MolmoBot, making calls faster, and adding FLUX for the tasks that
MolmoBot cannot do. Nothing after 1 December did so beyond doubt.

## How we tested

- One change per run.
- Before each run we wrote a prediction, and a rule for what happens after it: keep, drop or run again.
- From stage 2 on we judged FLUX changes on the 160 board episodes that FLUX serves ("FLUX part"), because MolmoBot's
  50 episodes add noise and no information.
- Episode files (`static.json`, joint and gripper traces) explained more than scores did.

**The noise.** One stage-1 run has 320 episodes and a standard error of about 0.027. The same image scored from 0.575 to
0.650 over 13 runs. One stage-2 run has 210 episodes, and the final image scored from 0.456 to 0.533 over 10 runs
(standard deviation 0.022).

## Stage 1: one simulator

320 MolmoSpaces episodes: pick 116, pick-and-place 128, next-to 16, open 30, close 30.

### The model and the camera

MolmoBot-DROID was trained on 1.8 million trajectories from this same simulator. Unchanged, in a wrapper, it scored
0.431 against 0.225 for the GR00T example.

It reads the left shoulder camera. The competition sends both, in a random order per episode. Our classifier (ImageNet
ResNet-18 features on a 3×5 grid, one linear layer) was right on 99.8% of held-out houses, and on all 320 episodes of
the first run: left first in 214, right first in 106.

### Thinking time

| Run | Change | Score | Model call | Share of the time limit with arm commands, failed episodes |
|---|---|---|---|---|
| v2 | 8 of 16 actions per chunk, 10 flow steps | 0.431 | about 490 ms | 34% |
| flow20 | 20 flow steps | 0.322 | not logged | 24% |
| replan4 | a new chunk every 4 actions | 0.203 | not logged | 18% |
| lead4 | asks 4 actions early | 0.475 | 488 ms | 36% |
| flow5 | 5 flow steps | 0.531 | 333 ms | 45% |
| flow5, all 16 actions | | 0.534 | 332 ms | |
| flow5, all 16 actions, no history frames | 2 images per call, not 4 | **0.600** | 235 ms | 74% |

The simulator charges thinking time to the episode, and up to 12 episodes share one GPU slice. Every failure we saw was
a timeout. Dropping the history frames gave the largest gain: less to encode, and the frames were older than in training.

After that the settings stopped mattering. Asking 4 or 6 steps early, 3 or 5 flow steps, 12 or 16 actions: all between
0.57 and 0.63.

### Arm speed

The wrapper can send the same joint targets faster than the 15 Hz of the training data.

| Rate | Scores |
|---|---|
| 15 Hz | 0.619, 0.603, 0.625, 0.591 |
| 17.5 Hz | 0.650, 0.638, 0.609 at first; 0.613 on average over 13 runs |
| 18.75 Hz | 0.569 |
| 20 Hz | 0.628, 0.613 |
| 25 Hz | 0.591 |

The first three runs at 17.5 Hz looked like a gain. Thirteen runs showed none.

### Other things that did not help

- **MolmoBot-Img-DROID**, the single-frame parent model: 0.584.
- **Less noise at the start of flow matching:** scale 0 gave 0.563, scale 0.5 gave 0.572 and 0.566, against a mean of
  0.613. The model needs its noise.
- **FLUX 3 Action alone:** 0.366. Better at opening, much worse at picking.
- **FLUX with real-time chunking:** 0.163. It switches to a new chunk when the answer arrives, and skips the actions whose
  time has passed. With calls of 1.1 to 1.6 s, about half of each chunk was already late. The arm stood still for up to
  34 s.

### The check that changed our plan

The organisers ran our stage-1 image elsewhere: 0.248 in RoboLab, and 1 of 30 on a real Franka with 5 safety stops.
The ten leading teams finished 0 to 3 of 30 each. FLUX 3 Action finished 6 of 10 on the same robot. A policy tuned to one
simulator was not a robot policy.

## Stage 2: two simulators

From 26 November the set was 50 standard and 55 lab tasks in each simulator, one episode each.

### Two models in one container (24 to 28 Nov)

| Model | MolmoSpaces standard | MolmoSpaces lab | RoboLab standard | RoboLab lab |
|---|---|---|---|---|
| MolmoBot | **0.600** | 0.145 | | |
| pi0.5 | | | 0.515 | 0.400 |
| FLUX 3 Action | 0.140 | **0.455** | **0.581** | **0.473** |

- **Router v1 crashed at start.** A `uv pip install` obeyed `VIRTUAL_ENV` and put MolmoBot's packages into pi0.5's
  environment. The build now imports both models' code, so this fails at build time.
- **FLUX fits beside MolmoBot** once its 8.9 GB text encoder is on the CPU. In bfloat16 a new instruction took 5 to 7 s
  there, in float32 about 2 s.
- **One lock for both models cost half of MolmoBot's score:** 16 of 50 instead of 31, with the arm waiting up to 2.9 s.
  One queue per model brought back 23. MolmoBot still has to share the GPU with FLUX.
- **Letting FLUX wait for MolmoBot (v5):** FLUX's waits grew by 65% and MolmoBot's did not shrink. Dropped.
- **MolmoBot at 3 flow steps (v6):** 55 ms less per call, the same skill. Kept.

### Where the time went (30 Nov)

Timing logs showed that FLUX was the bottleneck: 4,811 calls of 1.19 s each in a 94-minute run, so its queue was never
empty, and a call waited 1.07 s on average before it started.

Black Forest Labs' one-step package cut the call to 0.34 s and the wait to 0.23 s. RoboLab went from a mean of 0.474
(3 runs) to 0.557 (4 runs). This is the last change that moved the score beyond doubt.

Our first image with it was refused. We had added the new weights on top of the old ones, and it unpacked to 56.3 GB
against a limit of 55.

### Routing without a label (2 to 3 Dec)

Until then the router read the simulator's name from the request. The organisers announced that this field would become
empty, as on the real robot, and it did within a day. Routing on the instruction text gave the same split.

The first pattern missed 1,301 of 13,123 public MolmoSpaces pick instructions ("pick up **some** ...", object names with
"and"). The final one misses 14.

We also considered rewording instructions for FLUX. 50 of the 55 MolmoSpaces lab instructions and all 10 real-robot ones
were already word for word in its training captions, so we left them alone.

### Chunk length, steps and seams (2 to 5 Dec)

| Version | Change to FLUX | FLUX part of 160 | Verdict |
|---|---|---|---|
| v7, v7t, v7t2 | one-step, the base for the rest | 77.8, 78.5, 81.6, 79.1 | base, mean 79.2 |
| v8 | a new chunk after 16 actions, not 28 | 59.8, 63.4 | dropped |
| v9t2 | two sampling steps | 70.4 | dropped |
| v10t | asks as early as recent calls were slow | 80.8 | no gain, more calls |
| v11 | blends each chunk into the last command over 8 steps | 85.3, 75.0 | no gain |
| v12 | v10t and v11 together | 75.6 | no gain |
| v13 | blends over 14 steps | 79.1 | no gain |

The seam is real. At each new chunk the joint command jumped 0.126 rad (median) against 0.024 between steps inside a
chunk, and mostly backwards (median cosine −0.45 with the last motion). Smoothing it looked better and scored the same.

### The gripper (5 to 9 Dec)

"Held the object, never placed it" was the largest group of lab failures. In the traces, FLUX's grip command sags while
an object is held: from about 0.82 to 0.60 over 325 lost-object moments. Fingers on an object sit between 0.65 and 0.89,
so the lower command opens them.

| Version | Close at | Reopen at | FLUX part of 160 | RoboLab |
|---|---|---|---|---|
| base | no snap | | 79.2 (4 runs) | 0.557 |
| v14b | 0.5 | below 0.5 | 77.3 (1 run) | 0.575 |
| v14 | 0.5 | 0.3 | 81.1 (4 runs) | 0.563 |
| **v15** | 0.5 | 0.15 | 79.9 (10 runs) | 0.560 |
| v17 | 0.5 | 0.15, or early if the gripper closed on nothing | 78.7 (2 runs) | 0.569 |
| v18 | 0.5 | 0.05 | 77.2 (3 runs) | 0.561 |

**The snap does not measurably raise the score.** After six runs we thought it did, by 0.03 on RoboLab. That estimate
rested on few runs, and on a base that included the weaker two-step version. Over 14 runs of v14 and v15 RoboLab is
0.561, against 0.557 for the same image without the snap. The sag is real. Fixing it changed how the gripper moves, not how
often the task succeeds.

We kept v15 because it led after two runs (84.7 against 81.1 for v14) and had passed the real-robot check. Eight more
runs took that lead away.

## The fine-tunes

Both trained MolmoBot's action expert only, and never on evaluation data.

| | First (7 Nov) | Second (7 Dec) |
|---|---|---|
| Data | our own simulated open and close demos, with one shard each of pick and pick-and-place | 2 + 2 training shards of MolmoBot-Data, pick and pick-and-place |
| Learning rate, steps | 5e-5, 3,000 | 1e-5, 1,500 |
| Aim | open and close | pick and pick-and-place |
| Result | 0.513 and 0.500, from a mean of 0.614 | 180, 188 and 180 of 320 (steps 500, 1,000, 1,500), from 195 |
| Cost | about $8, H100 | about $4, H100 |

The first lost about 12 picks and 25 pick-and-places, and did not open or close better. Its loss on held-out demos had
looked fine. For the second we set a gate first: a private 320-episode test that had to show a clear gain. It did not, so
it never went to the board.

## The real robot

The final image on Positronic's Franka, 8 to 10 December, 90 s limit (60 s for the last task):

| Task | Result | Task | Result |
|---|---|---|---|
| Sponge in bowl | 2 of 2 | Towel onto the bowl | 1 of 1 |
| Banana on the left plate | 2 of 2 | Lid on the pan | 1 of 1 |
| Marker in mug | 1 of 2 | Move the cup left | 1 of 1 |
| Cube in bowl | 1 of 1 | Open the drawer | 1 of 1 |
| Fork on plate | 1 of 1 | Close the drawer | 1 of 1 |
| Spoon in bowl | 1 of 1 | Pen out of the mug | 1 of 1 |
| Turn the spoon | 0 of 1 | Marker into bowl | 0 of 1 |
| Close the box | 0 of 1 | Cup in the drawer | 0 of 1 |
| Yellow block in cup | 0 of 1 | Bottle in the bowl | 0 of 1 |

14 of 21. In the first run the median episode took 17 s, a policy call 0.27 s, and the arm waited for the policy 10% of
the time. There was no safety stop.

## All stage-2 runs

Every finished run of a router on the final task set, computed from `status.json` in each folder. FLUX part counts
successes out of 160.

| Version | Folder starts with | MolmoSpaces std / lab | RoboLab std / lab | Total | FLUX part |
|---|---|---|---|---|---|
| Router v2 (pi0.5, not FLUX) | `1b2438081ce2c3a8` | 0.600 / 0.145 | 0.515 / 0.400 | 0.408 |  |
| Router v3 | `1abfb6b100072f1` | 0.320 / 0.364 | 0.607 / 0.491 | 0.445 | 77.4 |
| Router v4 | `6de91f2733840fef` | 0.480 / 0.400 | 0.524 / 0.491 | 0.472 | 75.2 |
| Router v4 | `24a6fd5732d5695` | 0.460 / 0.400 | 0.553 / 0.491 | 0.475 | 76.7 |
| v6 | `7fd3fce74a1c132` | 0.460 / 0.364 | 0.502 / 0.400 | 0.429 | 67.1 |
| v6 | `54b1d5bd09431785` | 0.500 / 0.436 | 0.535 / 0.473 | 0.484 | 76.7 |
| v6 | `f38be3926aefac3` | 0.480 / 0.455 | 0.549 / 0.400 | 0.469 | 74.5 |
| v7 | `332c67ee3dd12ae5` | 0.480 / 0.345 | 0.649 / 0.491 | 0.488 | 78.5 |
| v7 | `194222ea721c348e` | 0.580 / 0.382 | 0.616 / 0.473 | 0.509 | 77.8 |
| v8 | `50503d714daca393` | 0.460 / 0.273 | 0.537 / 0.327 | 0.394 | 59.8 |
| v8 | `24b64e32a65bc18e` | 0.480 / 0.327 | 0.608 / 0.273 | 0.416 | 63.4 |
| v7t | `7f4a1665e32d32a4` | 0.540 / 0.382 | 0.672 / 0.491 | 0.517 | 81.6 |
| v10t | `6ec6a4bc62600557` | 0.480 / 0.418 | 0.637 / 0.473 | 0.499 | 80.8 |
| v7t2 | `1b61daac7c98cbf5` | 0.580 / 0.400 | 0.602 / 0.491 | 0.515 | 79.1 |
| v9t2 | `8db203f1a8007c` | 0.520 / 0.345 | 0.547 / 0.436 | 0.459 | 70.4 |
| v11 | `3410a21080316cc2` | 0.420 / 0.473 | 0.647 / 0.491 | 0.506 | 85.3 |
| v11 | `5c3b822a6189012e` | 0.460 / 0.400 | 0.561 / 0.455 | 0.467 | 75.0 |
| v12 | `7b0d164afe32dd2b` | 0.540 / 0.364 | 0.632 / 0.436 | 0.488 | 75.6 |
| v13 | `229f95066eec5578` | 0.480 / 0.473 | 0.542 / 0.473 | 0.491 | 79.1 |
| v14b | `a7a0ff3a10eed9b` | 0.540 / 0.309 | 0.647 / 0.509 | 0.497 | 77.3 |
| v14 | `4f409e2bd01c509b` | 0.600 / 0.382 | 0.643 / 0.473 | 0.520 | 79.2 |
| v14 | `4924f777de625ed7` | 0.540 / 0.436 | 0.677 / 0.545 | 0.547 | 87.8 |
| v14 | `76c2696fb8caadd2` | 0.560 / 0.382 | 0.627 / 0.473 | 0.507 | 78.4 |
| v14 | `2b68d5556678fa30` | 0.400 / 0.400 | 0.622 / 0.473 | 0.472 | 79.1 |
| v15 | `31fb3a7bdcc27293` | 0.500 / 0.473 | 0.702 / 0.418 | 0.519 | 84.1 |
| v15 | `70202cd417995567` | 0.460 / 0.364 | 0.685 / 0.564 | 0.515 | 85.2 |
| v15 | `751f859e8fa316fd` | 0.520 / 0.364 | 0.640 / 0.455 | 0.490 | 77.0 |
| v15 | `535b2730563d134e` | 0.520 / 0.309 | 0.617 / 0.400 | 0.456 | 69.8 |
| v15 | `4d7049f73153d2e1` | 0.520 / 0.345 | 0.606 / 0.527 | 0.497 | 78.3 |
| v15 | `2e16fd48c9644eef` | 0.480 / 0.382 | 0.683 / 0.473 | 0.501 | 81.1 |
| v15 | `2edfa15b32e76073` | 0.460 / 0.382 | 0.649 / 0.473 | 0.488 | 79.5 |
| v15 | `920ee1c35bc385d` | 0.520 / 0.309 | 0.672 / 0.455 | 0.484 | 75.6 |
| v15 | `b6b5245bd1978fe` | 0.520 / 0.418 | 0.652 / 0.473 | 0.512 | 81.6 |
| **v15, final entry** | `4f342bf4ca309735` | 0.500 / 0.491 | 0.640 / 0.509 | 0.533 | 87.0 |
| v17 | `320644bdf830ec80` | 0.500 / 0.327 | 0.612 / 0.545 | 0.493 | 78.6 |
| v17 | `730c8da34f29059a` | 0.420 / 0.364 | 0.657 / 0.473 | 0.475 | 78.8 |
| v18 | `4142d061a344b54b` | 0.480 / 0.345 | 0.618 / 0.491 | 0.481 | 76.9 |
| v18 | `28f962c07b3677a` | 0.500 / 0.345 | 0.684 / 0.455 | 0.491 | 78.2 |
| v18 | `60b53de3b25efdda` | 0.340 / 0.309 | 0.672 / 0.473 | 0.446 | 76.6 |

## Predictions

Written before the run. A hit means the result fell inside the range.

| Run | Predicted | Got | |
|---|---|---|---|
| Router v3, Total | 0.524 | 0.445 | miss |
| Router v4, Total | 0.515 | 0.475 | miss |
| v4 on the 320 stage-1 tasks | 0.55–0.60 | 0.572 | hit |
| v6, Total | 0.48–0.50 | 0.484 | hit |
| v6 with timing logs, Total | 0.43–0.49 | 0.469 | hit |
| v6, FLUX time per call | 0.6–1.0 s | 1.19 s | miss |
| v7, Total | 0.40–0.52 | 0.509 | hit |
| v8, Total | 0.47–0.55 | 0.394, 0.416 | miss |
| v10t, Total | 0.50–0.56 | 0.499 | miss |
| v7t2, Total | 0.48–0.55 | 0.515 | hit |
| v9t2, FLUX part | 72–86 | 70.4 | miss |
| v11, FLUX part | 76–92 | 85.3, then 75.0 | hit, miss |
| v12, FLUX part | 76–92 | 75.6 | miss |
| v13, FLUX part | 76–92 | 79.1 | hit |
| v14, FLUX part | 76–94 | 79.2, 87.8 | hit |
| v15, FLUX part | 76–92 | 84.1 | hit |
| v17, FLUX part | 80–94 | 78.6, 78.8 | miss |
| v18, FLUX part | 80–94 | 76.9, 78.2, 76.6 | miss |
| Second fine-tune, change from the base | within ±3 points | −4.7, −2.2, −4.7 points | miss, hit, miss |
| Real robot, first run | 2–4 of 6 | 5 of 6 | miss, better |
| Real robot, third run | 4–6 of 9 | 6 of 9 | hit |
| Real robot, fourth run | 1–2 of 3 | 2 of 3 | hit |

Our misses on the simulators were almost all too optimistic.

## Our mistakes

- **We read the rules too late.** That thinking time counts, and that 12 episodes share the server, was written down. We
  found out by losing two submissions.
- **We believed early runs.** 17.5 Hz, the seam blend, v15 and the snap itself all looked like gains after one to six
  runs. None held.
- **We sent the same image twice at once.** Both runs shared one server, so the two results were not independent.
- **We did not check the image size** before a submission, and lost a slot to it.
- **We left a GPU machine running** for 11 hours, because the script that waited for a push was matching its own name.
- **We never built a local test bench.** Every question cost a submission slot or credits.
