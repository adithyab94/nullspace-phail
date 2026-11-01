# Next submissions: 2 Nov 2026 (armed, unattended)

The team is away all day on 2 Nov, the last day with 5 slots. `tools/submit_20261102.sh` runs them from the
Linux PC; `HANDOVER.md` says what the Mac does afterwards. 1 Nov's plan and results are in `journal.md`, Day 4.

## The question: is MolmoBot-Img-DROID better than MolmoBot-DROID?

The two checkpoints' `config.yaml` files show that MolmoBot-DROID is MolmoBot-Img-DROID (single frame,
200k steps) fine-tuned for 50k more steps to read two frames per view, 8 steps apart (`n_obs_steps: 2`,
`obs_step_delta: 8`). Our best settings (`nohist`) send MolmoBot-DROID one frame per view: input it was not
trained on. MolmoBot-Img-DROID was trained on exactly that. Same action preset (`franka_joint`), cameras, 16-step
horizon and state input, so it is a weight swap: the image is the full recipe with
`MODEL=allenai/MolmoBot-Img-DROID`, `MODEL_REVISION=768d7e54ab99b750bdec45965ca3760a0f1d1462`.

Neither model has Franka open or close data, so open stays weak either way. A run is noisy by about ±0.02
(lead6 scored 0.619 and 0.603), so slot 1 and 2 are the same image.

| Slot | When | Name | Image | Digest |
|---|---|---|---|---|
| 1 | 00:01 UTC | `img-lead6` | `v7-img-h16-flow5-nohist-lead6` | `5b38555ad3fa…` |
| 2 | slot 1 has 10 episodes done | `img-lead6-rerun` | same | `5b38555ad3fa…` |
| 3 | same | `img-lead4` | `v7-img-h16-flow5-nohist-lead4` | `0c2799d94e58…` |
| 4 | same | `img-h8-lead4` | `v7-img-lead4-flow5-nohist` (replans every 8 steps) | `d4e7882680ca…` |
| 5 | slots 1–4 finished | best Img variant if ≥ 0.60, else `droid-lead6-final` | | |

If slot 1 errors or has no 10 episodes after 60 minutes, slots 2–4 rerun the current model instead
(`droid-lead6-rerun2`, `droid-nohist-rerun`, `droid-lead4-rerun`): the slots would be lost anyway.
All three Img images were checked offline (`RuntimeError: MolmoBot found no CUDA GPU.`, and
`single_frame: true` in the bundled config). Transaction keys: `nullspace-v7-<name>-20261102`.
