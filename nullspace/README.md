# Null Space: a robot policy without fine-tuning

Team **Null Space** in the Nebius × Positronic Physical AI Competition (PhAIL, Oct to Dec 2026).

The entry is a router over two public models, with no trained weights of our own:

- **MolmoBot-DROID** (AllenAI) takes the MolmoSpaces pick tasks whose instruction it was trained on.
- **FLUX 3 Action DROID** (Black Forest Labs, one-step distilled, FP8) takes everything else: the MolmoSpaces lab
  tasks, RoboLab and the real robot.
- A gripper snap on FLUX's output: close fully at a command of 0.5 or above, reopen only at 0.15 or below.

Write-up: [WRITEUP.md](WRITEUP.md), also at
[adithya.de](https://adithya.de/blog/how-far-a-robot-policy-gets-without-fine-tuning/).

## Results

| | |
|---|---|
| Stage-2 board, final entry | Total 0.533 (MolmoSpaces 0.495, RoboLab 0.571) |
| Same image, 10 board runs | mean Total 0.50, range 0.456 to 0.533 |
| Best board run (previous version, v14) | 0.547 |
| Real Franka, 18 tasks | 14 of 21 episodes, no safety stops |
| MolmoBot fine-tune (negative result) | 195 of 320 for the base, 180 to 188 for three checkpoints |

Single runs are noisy: one run of 210 pass/fail episodes moves the Total by about ±0.03 by chance. The journal records
a prediction before every run and the verdict after it.

## Where things are

| Path | What |
|---|---|
| `positronic/vendors/router/` | The router: which model takes a session, the per-version commands, the gripper snap |
| `positronic/vendors/flux3_action/` | FLUX 3 Action backend: text encoder on the CPU, captions encoded off the event loop |
| `positronic/vendors/molmobot/` | MolmoBot-DROID wrapper: shoulder-camera classifier, flow steps, early chunk requests |
| `docker/Dockerfile.serve-flux3-action` | FLUX 3 Action image (weights from the gated Hugging Face repositories) |
| `docker/Dockerfile.serve-molmobot-flux` | MolmoBot added to a FLUX image, one server for both |
| `docker/Dockerfile.patch-molmobot-flux` | Swaps the router code and command on a built image, no rebuild |
| `nullspace/journal.md` | The full lab notebook: every run, prediction, verdict, cost and mistake |
| `nullspace/results/` | Per-run status and result files of our own evaluations |
| `nullspace/tools/` | Submission, timing and episode-statistics scripts |
| `nullspace/finetune/`, `nullspace/datagen/` | The MolmoBot fine-tune and its demo generation (did not help) |

## Rebuilding the final image

Each Dockerfile's header has its full usage. In order:

1. `docker/Dockerfile.serve-flux3-action` with `FLUX_POLICY_SUBFOLDER=variants/sd-fp8r`. Needs a Hugging Face token
   with access to the gated FLUX 3 Action repositories, passed as a BuildKit secret. The token goes into no layer.
2. `docker/Dockerfile.serve-molmobot-flux` with `FLUX_IMAGE` set to the image from step 1.
3. `docker/Dockerfile.patch-molmobot-flux` with `BASE` set to the image from step 2 and
   `COMMAND=molmobot_flux_lab_flow3_sd_tasktype2_grip50h15` (the final entry, v15).

The image holds the FLUX weights. The FLUX Kommunity License allows non-commercial use only, so push it to a private
registry. The result is about 50 GB unpacked; the competition limit was 55 GB as the platform counts.

## Licence

Code and write-up: Apache License 2.0 ([LICENSE](../LICENSE)). This repository is a fork of
[Positronic-Robotics/positronic](https://github.com/Positronic-Robotics/positronic), under the same licence.

No model weights are included. The images download them at build time, each under its own licence: FLUX 3 Action
under the FLUX Kommunity License v1.0 (see `positronic/vendors/flux3_action/NOTICE`), MolmoBot-DROID and its
tokenizer under the licences on their Hugging Face pages.

The robot evaluations in this work ran on the Positronic Robotics platform (<https://positronic.ro/>).
