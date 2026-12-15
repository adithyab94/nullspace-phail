# Null Space: two public robot models, one router, no fine-tuning

**[Read the full story, with interactive charts and videos, on my blog →](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/)**

**Run the same image ten times before you believe any improvement.** We ran our final image ten times. Nothing changed
between the runs, and the score went from 0.456 to 0.533. Our most convincing idea, a fix for a gripper that let go of
objects, looked like +0.03 on RoboLab after six runs. After fourteen runs the gain was gone.

![Total score per run for four versions. The final image, run ten times, covers 0.456 to 0.533, about the same range as the versions before it.](nullspace/media/noise.svg)

This is our entry for the Nebius × Positronic Physical AI Competition (PhAIL, October to December 2026): one Docker image
with two public robot policies and a small router. It drives a simulated or a real Franka arm from three camera images
and a sentence such as "put the banana on the plate". We trained neither policy.

![A real Franka arm picks up a banana and puts it on a red plate.](nullspace/media/real-robot.gif)

*The final image on Positronic's real Franka, in real time: "put the banana on the plate on the left". It did 14 of 21
episodes over 18 tasks, with no safety stops.*

## Reproduce

```bash
git clone https://github.com/adithyab94/nullspace-phail   # git, not the zip file: the build needs the tag final-entry
cd nullspace-phail
nullspace/build_final.sh docker.io/<you>/<private-repo>:nullspace-v15
```

> **What to expect:** a Total of about **0.50**, usually between 0.45 and 0.55. Our entry's 0.533 was the best of ten
> runs of that image, so one run of yours will probably score lower.

You need Docker, about 120 GB of disk and a Hugging Face account with access to the FLUX weights, which are for
non-commercial use only. The build takes about 25 minutes on a fast line and needs no GPU. Details: [Build the
image](#build-the-image) and [Run and score it](#run-and-score-it).

## Proof

| | Submitted image | Rebuilt from this repository |
|---|---|---|
| Submission | `4f342bf4ca309735` (final entry, "v15" in the notebook) | `70952911f30688a7` |
| Image digest | `sha256:b68df452ff35fe3979e74d910beaa3a351dc7e0e1bcdaeeaa792658389b40660` | `sha256:39b0adc2b38cf8f48ecf4e11f95101b30daed961cf85a648aed9b6632e9750a9` |
| Source | tag [`final-entry`](https://github.com/adithyab94/nullspace-phail/tree/final-entry) | fresh clone at [`e5cf72a9`](https://github.com/adithyab94/nullspace-phail/tree/e5cf72a9), empty cache |
| Total | **0.533** (MolmoSpaces 0.495, RoboLab 0.571). Mean of 10 runs: **0.499** | No score yet. The first run started on 15 December, and four more follow it. The mean of all finished runs goes here |
| Result files | [`4f342bf4ca309735`](nullspace/results/4f342bf4ca309735-v15-rr7) | |

These four files have the same SHA-256 in both images:

| File | SHA-256 |
|---|---|
| `router/instructions.py` | `7d1ba14a327a399907830cf6a4a62c52359519e6faeb7c44caaa5379c3535e04` |
| `router/model.py` | `706e6a79a4fc49148064e642c91d1b0c50237d2b1ccf35997a45e388884a6e27` |
| `router/server.py` | `c9605bcc31d27f8bca765a94a53186d3505cf82b772936b79e5e8849fdeec5e9` |
| MolmoBot weights, `model.pt` | `674fd8fb27624fa7b8eecb69d5e4466a1bbc6409fbb8c129af122f31c0f9fb10` |

Check your own build against them:

```bash
docker run --rm --entrypoint sha256sum <image> \
    /positronic/positronic/vendors/router/{instructions,model,server}.py /opt/molmobot-droid/model.pt
```

The installed Python packages also have the same versions. The digests differ because a Docker digest covers file dates
too. We did not hash the FLUX weights in the two images; both builds download the same pinned commit.

## Read more

The story is in [WRITEUP.md](nullspace/WRITEUP.md), also
[on the web](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/). The experiments, predictions and
mistakes are in the lab notebook, [journal.md](nullspace/journal.md). This repository is a fork of Positronic; its own
README is now [README.positronic.md](README.positronic.md).

**Contents:** [The problem](#the-problem) · [What is in the image](#what-is-in-the-image) ·
[How one request is served](#how-one-request-is-served) · [Why each part is there](#why-each-part-is-there) ·
[Build the image](#build-the-image) · [Run and score it](#run-and-score-it) · [Results](#results) ·
[What did not work](#what-did-not-work) · [Use parts of this](#use-parts-of-this) ·
[What we changed in Positronic](#what-we-changed-in-positronic) · [Files](#files) ·
[Licence](#licence) · [Thanks](#thanks)

## The problem

The competition runs a policy image against two simulators, MolmoSpaces and RoboLab, with 105 pass-or-fail episodes in
each. The Total is the mean of the two scores. Three limits shaped the design:

- **Time is real.** The episode clock runs while the model thinks. A slow answer leaves the arm standing still.
- **The image gets a 24 GB share of one GPU**, no network, and up to 12 episodes at once.
- **The image may not know where it is.** From December, nothing in the request named the simulator, as on the real
  robot. Only the instruction tells the tasks apart.

## What is in the image

| Part | Version | Job |
|---|---|---|
| [MolmoBot-DROID](https://huggingface.co/allenai/MolmoBot-DROID) (AllenAI) | `cbe6ec35`, BF16, 3 flow steps | Pick, pick-and-place, open and close tasks, in MolmoSpaces' wording |
| [FLUX 3 Action DROID](https://huggingface.co/black-forest-labs/flux-3-action-droid) (Black Forest Labs) | `3d0887bd`, `variants/sd-fp8r`: one sampling step, FP8 | Everything else: lab tasks, RoboLab, the real robot |
| Router | this repository, tag `final-entry` | Picks the model for each episode, and cleans up FLUX's gripper command |
| Left/right camera classifier | `positronic/vendors/molmobot/shoulder_side.npz` | Finds the left shoulder camera for MolmoBot |
| Positronic's policy server | this repository | Speaks the competition's protocol on port 8000 |

The classifier is the only thing in the image that we trained: one linear layer on ImageNet ResNet-18 features.

## How one request is served

```text
 3 camera images + arm state + instruction
                  │
                  ▼
   does the instruction match MOLMOBOT_TASK_V2 ?      (decided once per episode)
          │ yes                        │ no
          ▼                            ▼
  find the left shoulder camera   FLUX 3 Action, all 3 cameras
  MolmoBot, 3 flow steps          1 sampling step
  16 actions                      32 actions
          │                            │
          │                       snap the gripper:
          │                       close at ≥ 0.5, reopen at ≤ 0.15
          ▼                            ▼
   drop the first 4 actions: the arm already moved through them
                  │
                  ▼
      joint positions at 15 Hz; the next request leaves
      4 steps (0.27 s) before this chunk ends
```

Each model has its own queue, so a MolmoBot call never waits in line behind FLUX calls.

The router is short. Read it in this order:
[`instructions.py`](positronic/vendors/router/instructions.py) (the pattern),
[`model.py`](positronic/vendors/router/model.py) (routing, queues, gripper snap),
[`server.py`](positronic/vendors/router/server.py) (one named command per version; the final entry is
`molmobot_flux_lab_flow3_sd_tasktype2_grip50h15`).

## Why each part is there

"Lab tasks" are the 55 tasks in each simulator that copy the organisers' real lab. "Standard tasks" are the other 50.

### Why two models

Each model wins where its training data came from. MolmoBot was trained on 1.8 million trajectories from the
MolmoSpaces simulator, FLUX 3 Action DROID on real DROID robot data. On the same stage-2 tasks:

| Success rate | MolmoBot | FLUX 3 Action |
|---|---|---|
| MolmoSpaces, standard tasks | **0.600** | 0.140 |
| MolmoSpaces, lab tasks | 0.145 | **0.455** |

On the RoboLab lab tasks FLUX scored 0.473, and pi0.5, our first partner for MolmoBot, 0.400. No single model was good
at all of it.

### Why route on the instruction

It is the only signal that is always there. MolmoSpaces' generator writes "pick up the X" and "pick up the X and
**place** it ..."; people write "**put** the X in the Y". One regular expression separates them. It matches 13,109 of
13,123 public MolmoSpaces pick instructions, 3 of the 110 RoboLab instructions we have seen, and none of the 55
MolmoSpaces lab instructions.

### Why the one-step FLUX

Speed was worth more than careful sampling here. Black Forest Labs publishes a distilled package that samples in one
step instead of four. A call on the competition GPU went from 1.19 s to 0.34 s, and RoboLab from a mean of 0.474 (3 runs)
to 0.557 (4 runs). Two steps with the same package scored lower (0.489, one run).

### Why FP8, and the text encoder on the CPU

To fit two models in 24 GB. FLUX in FP8 alone peaks at 19.5 GB with its 8.9 GB text encoder on the GPU. The instruction
does not change inside an episode, so the encoder runs on the CPU in float32, takes about 2 s per new instruction, and
its answer is cached. It runs on its own thread, because otherwise one new instruction stalls every other episode.

### Why three flow steps for MolmoBot

Three steps scored the same as five on 320 episodes (0.594 and 0.597) and save 55 ms per call. That also leaves more of
the GPU to FLUX.

### Why ask early and drop four actions

A request sent when the arm has run out of actions costs a pause every time. We ask 4 steps early, so the old chunk
covers the first 0.27 s of thinking. The new chunk was planned from the moment of the request, so its first 4 actions
are stale, and the server drops them.

### Why the camera classifier

MolmoBot uses the left shoulder camera only. The competition sends both shoulder cameras, in a random order for each
episode, and does not say which is which. The right view looks like a mirrored left view, so the wrong camera gives
MolmoBot a mirrored world. The classifier keeps a 3×5 grid of features, because global pooling throws away left and
right. It was right on 99.8% of held-out houses.

### Why the gripper snap

FLUX's grip command sags while it carries an object. In 325 moments where a held object was lost, the command had slid
from about 0.82 to 0.60. Fingers closed on an object sit between 0.65 and 0.89, so a smaller command opens them.
So we send only 0 or 1: close at 0.5 or above, then stay closed until the command falls to 0.15 or below.

Two thresholds, because with one cut at 0.5 the gripper flickers: the one run we gave it scored 0.309 on the MolmoSpaces
lab tasks, against about 0.39.

**The snap does not measurably raise the score.** Early runs suggested +0.03 on RoboLab. Over 14 runs the mean is 0.561,
against 0.557 for the same image without it (4 runs). We kept it because the traces are clean, it cost nothing we could
measure, and it had passed the real-robot check.

### Why this image and not v14

v14 reopens at 0.3 and v15 at 0.15. Nothing else differs. After two runs v15 looked better on the tasks that FLUX serves
(84.7 of 160 against 81.1), so it became the final entry and went to the real robot. After ten runs that lead was gone
(79.9). **We cannot tell v14 and v15 apart.** v14 has our best single run, 0.547, and a mean of 0.512 over 4 runs.

## Build the image

### What you need

- Linux on amd64 with Docker 23 or later, git, and about 120 GB of free disk. The build needs no GPU.
- A Hugging Face account with access to
  [flux-3-action-droid](https://huggingface.co/black-forest-labs/flux-3-action-droid) and
  [flux-3-action-base](https://huggingface.co/black-forest-labs/flux-3-action-base). Accept the licence on both pages;
  access is automatic. Then run `hf auth login`.

### Build

Run the three commands under [Reproduce](#reproduce). From a fresh clone with an empty cache this took us 25 minutes on a
280 Mbit/s line, and made an image of 47.1 GB unpacked. The competition limit was 55 GB.

The script runs the three steps that made the submitted image:

| Step | Dockerfile | What it adds |
|---|---|---|
| 1 | [`serve-flux3-action`](docker/Dockerfile.serve-flux3-action) with `FLUX_POLICY_SUBFOLDER=variants/sd-fp8r` | Black Forest Labs' serving code and the FLUX weights |
| 2 | [`serve-molmobot-flux`](docker/Dockerfile.serve-molmobot-flux) on step 1 | MolmoBot, the classifier's backbone, and one server for both models |
| 3 | [`patch-molmobot-flux`](docker/Dockerfile.patch-molmobot-flux) on step 2 | The three router files from the tag `final-entry`, and the name of the command to run |

**Why three steps:** the weights are large and the router is small. With the router in the last step, testing a new idea
meant pushing about 10 kB, not 34 GB. Every router version from v8 on is a new step 3 on the same step 2.

The models, Black Forest Labs' and AllenAI's code and the Python base image are pinned by commit or digest. The Hugging
Face token is passed as a build secret and ends up in no layer.

**Compared with the submitted image:** the [checksums](#proof) match, and so does the rest of Positronic's source that
the server runs. The `nullspace/` folder stays out of the build, because the server does not read it. `main` has three
later router options (v16 to v18) that the final entry does not use.

### Keep it private

The image contains the FLUX weights, under a licence for non-commercial use only. Push it to a private repository. This
is also why we publish the recipe and not our own image.

## Run and score it

The server needs an NVIDIA GPU with 24 GB, no network and no arguments, and answers on port 8000:

```bash
docker run --rm --network none --gpus all <image>           # loads both models and warms up
bash docker/test_policy_image.sh --gpu <image>              # the organisers' own check, after a push
```

To get a score, [register with Positronic](docs/nebius-competition.md#register) and submit the image by digest:

```bash
docker push docker.io/<you>/<private-repo>:nullspace-v15
positronic eval run --policy-image=docker.io/<you>/<private-repo>@sha256:<digest> \
    --eval=competition.sim_stage_2_v5 --transaction-key="<a name for this attempt>" \
    --registry-username=<you> --registry-password-file=<a file with a read-only token>
positronic eval status --id=<submission id>
```

Expect a Total between about 0.45 and 0.55. One run is 210 pass-or-fail episodes, so chance alone moves it by about
±0.03.

## Results

Means over all stage-2 board runs of each version:

| Version | Change | Runs | MolmoSpaces | RoboLab | Total |
|---|---|---|---|---|---|
| v6 | Four-step FLUX, no snap | 3 | 0.448 | 0.474 | 0.461 |
| v7, v7t, v7t2 | One-step FLUX, no snap | 4 | 0.457 | 0.557 | 0.507 |
| v14 | Snap, reopen at 0.3 | 4 | 0.460 | 0.563 | 0.512 |
| **v15** | **Snap, reopen at 0.15 (final entry)** | **10** | **0.439** | **0.560** | **0.499** |

The one-step FLUX is the last change that clearly helped. The last three rows are the same within noise. MolmoBot's 50
standard tasks alone swing from 20 to 30 successes between runs of the same image, which is why we judged FLUX changes on
FLUX's tasks. All 39 runs are in the [notebook](nullspace/journal.md#all-stage-2-runs).

On the real robot, the final image did 14 of 21 episodes over 18 tasks, with most successes in about 15 s. Our stage-1
image, tuned for speed in one simulator, had done 1 of 30 there.

## What did not work

In stage 2 each idea was one change, with a prediction and a keep-or-drop rule written down before the run. "Of 160"
counts successes on the 160 board tasks that FLUX serves. One-step FLUX without any of these changes: 79.2 (4 runs).

| Idea | Result | What we took from it |
|---|---|---|
| Twice the denoising steps, or replanning twice as often (stage 1) | 0.322 and 0.203, from 0.431 | The clock charges for every call |
| Replan FLUX every 16 steps instead of 28 (v8) | 59.8 and 63.4 of 160 | FLUX needs its long chunks |
| Two FLUX sampling steps instead of one (v9t2) | 70.4 of 160 | The extra step did not pay for its time |
| Blend each new chunk into the last command (v11) | 85.3, then 75.0 of 160 | The first run was luck. Run it twice |
| Let a gripper that closed on nothing reopen early (v17) | 78.6 and 78.8 of 160 | It probably also lets go of thin objects |
| Reopen only at 0.05 (v18) | 77.2 of 160, 3 runs | Waiting too long costs good placements |
| Snap the gripper (v14, v15) | 80.3 of 160, 14 runs | A real flaw in the traces need not be what limits the score |
| Fine-tune MolmoBot's action expert | 180, 188 and 180 of 320, from 195 | A little more data from the same simulator added no skill |

## Use parts of this

- **The gripper snap** is cheap to try on a policy with a continuous grip command. Plot your command against the measured
  finger position first, and compare several runs with and without it. It is `_snap_grip` in
  [`model.py`](positronic/vendors/router/model.py).
- **The router** takes any two models that speak the same action format. Give each its own queue (`inference_lane`).
- **The camera classifier** can be refitted with
  [`shoulder_side_fit.py`](positronic/vendors/molmobot/shoulder_side_fit.py).
- **A baseline without training:** this image scores 0.499 on average over 10 runs. If you fine-tune a policy for these
  tasks, compare the mean of several runs with that number. One run of 0.55 is not enough: an image of ours with a mean
  of 0.512 also reached 0.547 once.
- **The method:** run the same image several times before testing any idea. Our same-image spread was wider than the
  effect of most of our ideas.

## What we changed in Positronic

This repository is a fork, not a wrapper around Positronic, because two changes go into its own server code. Everything
else is in new folders. The [full diff](https://github.com/adithyab94/nullspace-phail/compare/824d8b8292...main) against the
upstream commit we started from shows all of it.

| Where | Change | Why |
|---|---|---|
| `positronic/offboard/server.py`, `spec.py` | One queue per model instead of one for the whole server; a log line with each session's waiting and model time | One lock made MolmoBot wait behind FLUX, and cost it half its score |
| `positronic/vendors/flux3_action/` | Text encoder on the CPU, on its own thread; timing logs; a setting for the number of sampling steps | To fit beside MolmoBot in 24 GB |
| `positronic/vendors/router/` | New | The router and the gripper snap |
| `positronic/vendors/molmobot/` | New | MolmoBot's wrapper and the camera classifier |
| `docker/Dockerfile.serve-molmobot-*`, `docker/Dockerfile.patch-*` | New | Our images |
| `README.md` | Replaced by this page; upstream's is [`README.positronic.md`](README.positronic.md) | So that our entry comes first |
| `docker/Dockerfile.serve-flux3-action`, `.dockerignore` | Base image pinned by digest; `nullspace/` left out of the image | The same build every time |

## Files

| Path | What |
|---|---|
| [`nullspace/build_final.sh`](nullspace/build_final.sh) | Builds the final entry |
| [`nullspace/WRITEUP.md`](nullspace/WRITEUP.md) | The write-up |
| [`nullspace/journal.md`](nullspace/journal.md) | The lab notebook: experiments, predictions, all stage-2 runs, mistakes |
| [`nullspace/media/`](nullspace/media) | Charts and clips for this page and the write-up |
| [`nullspace/results/`](nullspace/results) | Status and result files of our runs |
| [`nullspace/tools/`](nullspace/tools) | Scripts to download results and reduce them to timing and episode statistics |
| [`nullspace/finetune/`](nullspace/finetune), [`nullspace/datagen/`](nullspace/datagen) | The fine-tunes that did not help. Nothing from them is in the final image |
| [`positronic/vendors/router/`](positronic/vendors/router) | The router |
| [`positronic/vendors/flux3_action/`](positronic/vendors/flux3_action) | FLUX 3 Action backend |
| [`positronic/vendors/molmobot/`](positronic/vendors/molmobot) | MolmoBot wrapper and camera classifier |

The `docker/Dockerfile.patch-*` files other than `patch-molmobot-flux` are from earlier experiments. Their default base
images are private to us, and you do not need them to build the final entry.

## Licence

Code and write-up: Apache License 2.0 ([LICENSE](LICENSE)). This is a fork of
[Positronic-Robotics/positronic](https://github.com/Positronic-Robotics/positronic), under the same licence.

This repository holds no policy weights. The build downloads them, each under its own licence: FLUX 3 Action under the
FLUX Kommunity License v1.0, non-commercial (see the [notice](positronic/vendors/flux3_action/NOTICE)), and
MolmoBot-DROID under Apache 2.0.

## Thanks

Thank you to [Nebius](https://nebius.com) and [Positronic Robotics](https://positronic.ro/) for the credits, and for
running the competition.

The robot evaluations in this work ran on the Positronic Robotics platform (<https://positronic.ro/>).
