"""MolmoBot for MolmoSpaces sessions, and a general DROID model (pi0.5 or FLUX 3 Action) for every other session.

MolmoBot was trained on MolmoSpaces and leads there; on RoboLab and the real robot it scores far below pi0.5. Both
models run on one GPU: MolmoBot in this process (torch), pi0.5 in openpi's ``serve_policy.py`` subprocess (JAX, which
does not preallocate). The client stack is the same for every session, because the server sends it before the first
observation: both models speak joint positions at 15 Hz, and the client requests each chunk ``LEAD_STEPS`` early.
"""

import sys

import configuronic as cfn
import pos3

from pimm.logging import init_logging
from positronic.offboard.server import serve
from positronic.offboard.spec import PolicyDeployment
from positronic.policy import Sequential
from positronic.policy.codecs import ResizeMode, TransformImages
from positronic.policy.processors import ChunkedSchedule, ConstantDuration, DelayEstimate
from positronic.vendors import flux3_action
from positronic.vendors.flux3_action import codecs as flux_codecs
from positronic.vendors.flux3_action.server import flux3_action_model
from positronic.vendors.molmobot import codecs as molmobot_codecs
from positronic.vendors.molmobot.server import FINETUNE_ACTION_EXPERT, molmobot_model
from positronic.vendors.openpi import codecs as openpi_codecs
from positronic.vendors.openpi import ensure_paligemma_tokenizer
from positronic.vendors.openpi.server import openpi_model
from positronic.vendors.router.instructions import GENERATED_INSTRUCTION, MOLMOBOT_TASK, MOLMOBOT_TASK_V2
from positronic.vendors.router.model import AdaptiveSkip, Route, RoutedModel

MOLMO_SPACES = 'remote.molmo_spaces.'
FPS = 15.0
# Both checkpoints predict at 15 Hz: MolmoBot 16 steps, pi0.5 DROID jointpos 15. A request 4 steps before the chunk
# in play ends keeps the arm moving while the model infers; each model drops the 4 steps that the old chunk covers.
LEAD_STEPS = 4
PI05_CHECKPOINTS_DIR = '/opt/positronic/checkpoints/pi05_droid_jointpos'
# FLUX 3 Action DROID, gd-fp8r, as the Hugging Face cache of `docker/Dockerfile.serve-flux3-action` holds it.
FLUX_PYTHON = '/opt/flux-action/.venv/bin/python'
FLUX_CHECKPOINT = 'black-forest-labs/flux-3-action-droid'
FLUX_REVISION = '3d0887bdc7acee1686b19afac267125d519ff4f1'
FLUX_SUBFOLDER = 'variants/gd-fp8r'


@cfn.config(
    molmobot=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=LEAD_STEPS),
    pi05=openpi_model.override(checkpoints_dir=PI05_CHECKPOINTS_DIR, config_name='pi05_droid_jointpos'),
    molmobot_codec=molmobot_codecs.droid,
    pi05_codec=openpi_codecs.droid_jointpos,
    pi05_skip_steps=LEAD_STEPS,
    molmobot_prefix=MOLMO_SPACES,
)
def routed_model(molmobot, pi05, molmobot_codec, pi05_codec, pi05_skip_steps: int, molmobot_prefix: str):
    """MolmoBot for sessions whose descriptor starts with ``molmobot_prefix``; pi0.5 for all others."""
    return RoutedModel(
        [Route('molmobot', molmobot, molmobot_codec), Route('pi05', pi05, pi05_codec, skip_steps=pi05_skip_steps)],
        prefixes={molmobot_prefix: 'molmobot'},
        default='pi05',
    )


@cfn.config(
    flux=flux3_action_model.override(
        checkpoint=FLUX_CHECKPOINT,
        revision=FLUX_REVISION,
        subfolder=FLUX_SUBFOLDER,
        flux_python=FLUX_PYTHON,
        cpu_text_encoder=True,
    ),
    molmobot=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=LEAD_STEPS),
    flux_codec=flux_codecs.droid_3cam,
    molmobot_codec=molmobot_codecs.droid,
    flux_skip_steps=LEAD_STEPS,
    molmobot_prefix=MOLMO_SPACES,
    molmobot_instruction=None,
    adaptive_skip=None,
    flux_fade_steps=0,
    flux_grip_threshold=None,
    flux_grip_open_below=None,
    molmobot_grip_threshold=None,
    flux_grip_empty_at=None,
)
def routed_flux_model(
    flux: cfn.Config,
    molmobot: cfn.Config,
    flux_codec,
    molmobot_codec,
    flux_skip_steps: int,
    molmobot_prefix: str,
    molmobot_instruction: str | None,
    adaptive_skip: AdaptiveSkip | None,
    flux_fade_steps: int,
    flux_grip_threshold: float | None,
    flux_grip_open_below: float | None,
    molmobot_grip_threshold: float | None,
    flux_grip_empty_at: float | None,
):
    """MolmoBot for sessions whose descriptor starts with ``molmobot_prefix``; FLUX 3 Action for all others.

    With ``molmobot_instruction``, MolmoBot takes only those of its sessions whose instruction matches it in full.

    FLUX loads first: its load and warm-up peak above what it holds once serving, and its backend frees the rest
    before MolmoBot takes its share of the GPU. Each FLUX answer drops the ``flux_skip_steps`` that the client
    plays the old chunk over; the arm holds still for the rest of a call, so the chunk starts where the arm is.
    With ``flux_fade_steps``, each FLUX chunk after the first starts at the last command of the one before, and the
    joint offset to the model's own plan fades out over that many steps (`Route.fade_steps`). A grip threshold snaps
    that route's gripper command to fully open or fully closed (`Route.grip_threshold`); with ``flux_grip_empty_at``
    a FLUX gripper observed closed that far (on nothing) may reopen past the hysteresis (`Route.grip_empty_at`).
    """
    flux_model = flux.instantiate()
    try:
        molmobot_model_ = molmobot.instantiate()
    except Exception:
        flux_model.close()
        raise
    return RoutedModel(
        [
            Route('molmobot', molmobot_model_, molmobot_codec, grip_threshold=molmobot_grip_threshold),
            Route(
                'flux',
                flux_model,
                flux_codec,
                skip_steps=flux_skip_steps,
                fade_steps=flux_fade_steps,
                grip_threshold=flux_grip_threshold,
                grip_open_below=flux_grip_open_below,
                grip_empty_at=flux_grip_empty_at,
                grip_state_key=flux3_action.GRIPPER_POSITION,
            ),
        ],
        prefixes={molmobot_prefix: 'molmobot'},
        default='flux',
        instructions=None if molmobot_instruction is None else {molmobot_prefix: molmobot_instruction},
        adaptive_skip=adaptive_skip,
    )


@cfn.config(fps=FPS, horizon_sec=16 / FPS, inference_lead_sec=LEAD_STEPS / FPS, compress_images=True)
def pipeline(fps: float, horizon_sec: float | None, inference_lead_sec: float, compress_images: bool):
    """The client stack every session gets. No server codec: each route encodes with its own.

    Frames go as JPEG (quality 90), which the real robot needs: raw frames make each call there 1.2 to 4.6 s slower.
    Each route's codec resizes the frames for its model.
    """
    schedule = ChunkedSchedule(fps, horizon_sec, inference_lead=ConstantDuration(inference_lead_sec))
    return PolicyDeployment(
        Sequential(schedule, TransformImages(640, 640, mode=ResizeMode.BOUND)), None, compress_images=compress_images
    )


# The adaptive lead: the client requests each chunk as long before the old one ends as its last calls took (mean of
# ADAPTIVE_LAST, capped at ADAPTIVE_MAX_SEC), so an answer arrives about when the old chunk ends and the arm does not
# stop to wait. With the fixed 4-step lead, a FLUX call (about 0.7 s end to end on the board) left the arm still for
# about 0.4 s of every 1.9 s chunk. The server drops the steps the lead covers (`AdaptiveSkip`), so each chunk still
# starts where the arm is. The offset is what the client sees beyond the server's own time: encoding, transfer and
# reading the answer (about 90 ms measured for MolmoBot in October).
ADAPTIVE_LAST = 5
ADAPTIVE_MAX_SEC = 0.9
ADAPTIVE_OFFSET_SEC = 0.08


@cfn.config(fps=FPS, horizon_sec=None, last=ADAPTIVE_LAST, max_sec=ADAPTIVE_MAX_SEC, compress_images=True)
def adaptive_pipeline(fps: float, horizon_sec: float | None, last: int, max_sec: float, compress_images: bool):
    """`pipeline` with the lead taken from the episode's measured call delays, not a constant."""
    schedule = ChunkedSchedule(fps, horizon_sec, inference_lead=DelayEstimate.mean(last=last, max_sec=max_sec))
    return PolicyDeployment(
        Sequential(schedule, TransformImages(640, 640, mode=ResizeMode.BOUND)), None, compress_images=compress_images
    )


adaptive_skip = AdaptiveSkip(
    fps=FPS, last=ADAPTIVE_LAST, max_sec=ADAPTIVE_MAX_SEC, offset_sec=ADAPTIVE_OFFSET_SEC, first_steps=LEAD_STEPS
)


# FLUX answers 32 steps a call, and a call takes 1.1 to 1.6 s on a competition slice: no horizon cap, so the client
# plays the whole chunk. MolmoBot's chunk (12 steps after its skip) is shorter than any cap.
flux_pipeline = pipeline.override(horizon_sec=None)

COMMANDS = {
    **{k: serve.override(model=routed_model, pipeline=pipeline) for k in ('', 'serve', 'molmobot_pi05')},
    'molmobot_flux': serve.override(model=routed_flux_model, pipeline=flux_pipeline),
    # MolmoBot for MolmoSpaces' generated tasks only; its lab tasks go to FLUX with RoboLab and the real robot.
    'molmobot_flux_lab': serve.override(
        model=routed_flux_model.override(molmobot_instruction=GENERATED_INSTRUCTION), pipeline=flux_pipeline
    ),
    # The same, with MolmoBot at 3 flow steps: a call computes 55 ms less (180 ms, not 235, measured alone), which
    # outweighs what sharing the GPU with FLUX adds to it (238 to 285 ms), and it leaves FLUX more of the GPU.
    # Alone on molmo.competition_v2 the two scored alike (0.594 at 3 steps, 0.597 at 5; both nohist, lead 4).
    'molmobot_flux_lab_flow3': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
        ),
        pipeline=flux_pipeline,
    ),
    # v6 with FLUX at 3 sampling steps, not the package's 4. FLUX's one lane was busy for the whole of the v6-timing
    # run (4811 calls x 1.19 s in 94 min) and calls waited 1.07 s on average before it; a step is one DiT pass.
    'molmobot_flux_lab_flow3_flux3': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder=FLUX_SUBFOLDER,
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
                num_inference_steps=3,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    # v6 with BFL's step-distilled FLUX package (one sampling step, same FP8r quantization) in place of the
    # guidance-distilled one (four steps). The image must carry the package: build with
    # FLUX_EXTRA_SUBFOLDER=variants/sd-fp8r.
    'molmobot_flux_lab_flow3_sd': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    # v7-sd with the step-distilled package sampled in 2 steps, not 1: each call about 0.3 s more on the backend
    # (0.34 s at 1 step on v7-sd-slim, 1 Dec). Tests whether a second step buys back skill the distillation lost.
    'molmobot_flux_lab_flow3_sd2': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
                num_inference_steps=2,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    # v7-sd with FLUX replanning twice as often: each chunk plays at most 16 steps (1.07 s), not the 28 left of
    # FLUX's 32 after the skip. Calls now take about 0.34 s on the backend (v7-sd-slim, 1 Dec), down from 1.19 s,
    # so FLUX can afford more of them. MolmoBot's chunk (12 steps after its skip) is under the cap and runs as before.
    'molmobot_flux_lab_flow3_sd_h16': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
        ),
        pipeline=pipeline.override(horizon_sec=16 / FPS),
    ),
    # v10: v7-sd-slim (`molmobot_flux_lab_flow3_sd`) with the adaptive lead in place of the fixed 4 steps, for both
    # routes: the client stack is one per session and is sent before the route is known.
    'molmobot_flux_lab_flow3_sd_adaptive': serve.override(
        model=routed_flux_model.override(
            molmobot_instruction=GENERATED_INSTRUCTION,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=0),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_skip_steps=0,
            adaptive_skip=adaptive_skip,
        ),
        pipeline=adaptive_pipeline,
    ),
    # v7-sd-slim and v10 routed by task type alone (`MOLMOBOT_TASK`), not by descriptor: the empty prefix matches every
    # descriptor, so the instruction decides. The simulators will send an empty descriptor, as the real robot does.
    'molmobot_flux_lab_flow3_sd_tasktype': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    'molmobot_flux_lab_flow3_sd_adaptive_tasktype': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=0),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_skip_steps=0,
            adaptive_skip=adaptive_skip,
        ),
        pipeline=adaptive_pipeline,
    ),
    # v7t with `MOLMOBOT_TASK_V2`: also "pick up some ..." and object names that hold "and", for unpublished tasks.
    'molmobot_flux_lab_flow3_sd_tasktype2': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    # v9t2: v7t2 with FLUX's 1-step package sampled in 2 steps (as v9): better actions on lab tasks, ~0.1 s more a call?
    'molmobot_flux_lab_flow3_sd2_tasktype2': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
                num_inference_steps=2,
            ),
        ),
        pipeline=flux_pipeline,
    ),
    # v11: v7t2 with FLUX's chunk boundaries faded. On v7t's 55 lab episodes each new FLUX chunk started 0.126 rad
    # (joint norm, median; p90 0.275) away from the last command, against 0.024 between steps inside a chunk: the arm
    # jumped about 5 steps' worth in 66 ms every 28 steps. The offset now fades out over 8 steps (0.53 s); gripper as is.
    'molmobot_flux_lab_flow3_sd_tasktype2_fade8': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_fade_steps=8,
        ),
        pipeline=flux_pipeline,
    ),
    # v12: v11's fade with v10's adaptive lead (routing as v7t2). v10 shortened the holds but replanned more often and
    # came out even (FLUX-part 80.8 vs 81.6); with each boundary faded, the extra replans may cost less.
    'molmobot_flux_lab_flow3_sd_adaptive_tasktype2_fade8': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=0),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_skip_steps=0,
            adaptive_skip=adaptive_skip,
            flux_fade_steps=8,
        ),
        pipeline=adaptive_pipeline,
    ),
    # v13: v11 with the fade over 14 steps (0.93 s, half the 28 played) instead of 8. v11 gained (FLUX-part 85.3 vs
    # 80.4); this tests whether a gentler join gains more or whether the arm now lags the new plan too long.
    'molmobot_flux_lab_flow3_sd_tasktype2_fade14': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_fade_steps=14,
        ),
        pipeline=flux_pipeline,
    ),
    # v14b: v7t2 with FLUX's gripper command snapped to 0 or 1 at 0.5. On v7t's 55 lab episodes FLUX commanded the
    # gripper between 0.15 and 0.85 in ~40% of steps. Where a held object was lost with the command above 0.5, the
    # command had sagged (0.82 -> 0.60) below the object's width (0.65-0.89 measured) and the fingers opened (0.73 ->
    # 0.55): 18 of 34 failures. Snapped, a closed gripper stays fully closed until FLUX clearly opens it.
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
        ),
        pipeline=flux_pipeline,
    ),
    # v14: v14b with hysteresis: closes at >= 0.5, opens only at <= 0.3, keeps its state between (no chatter).
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h30': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
            flux_grip_open_below=0.3,
        ),
        pipeline=flux_pipeline,
    ),
    # v15: v14 with a wider band: opens only at <= 0.15. v14b (no band) lost lab episodes to chatter (0.309 vs 0.409).
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
            flux_grip_open_below=0.15,
        ),
        pipeline=flux_pipeline,
    ),
    # v17: v15, and a FLUX gripper observed closed on nothing (>= 0.88; held objects stop it at 0.3 to 0.87) drops the
    # hysteresis, so FLUX can reopen after a missed grasp. In v14's lab runs a missed grasp stayed closed on nothing
    # for a median 67-80% of the episode, against 24% without the snap.
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15e88': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
            flux_grip_open_below=0.15,
            flux_grip_empty_at=0.88,
        ),
        pipeline=flux_pipeline,
    ),
    # v18: v15 with the band widened again: opens only at <= 0.05. On the pre-snap RoboLab run (v7t2), the raw command
    # after a held release bottoms out in 0.05-0.15 for 14% of releases in failed episodes but 3% in successful ones
    # (0.15-0.30, the step v14 -> v15 closed: 13% vs 8%); 68% of releases in successful episodes go below 0.05.
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h05': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
            flux_grip_open_below=0.05,
        ),
        pipeline=flux_pipeline,
    ),
    # v16: v15 with MolmoBot's action expert from the pick fine-tune v2 (MolmoBot-Data train shards, lr 1e-5), baked in
    # at `FINETUNE_ACTION_EXPERT` by docker/Dockerfile.patch-molmobot-flux-ft.
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15_mbft': serve.override(
        model=routed_flux_model.override(
            molmobot_prefix='',
            molmobot_instruction=MOLMOBOT_TASK_V2,
            molmobot=molmobot_model.override(
                num_flow_steps=3, frame_lag=0, skip_steps=LEAD_STEPS, action_expert=FINETUNE_ACTION_EXPERT
            ),
            flux=flux3_action_model.override(
                checkpoint=FLUX_CHECKPOINT,
                revision=FLUX_REVISION,
                subfolder='variants/sd-fp8r',
                flux_python=FLUX_PYTHON,
                cpu_text_encoder=True,
            ),
            flux_grip_threshold=0.5,
            flux_grip_open_below=0.15,
        ),
        pipeline=flux_pipeline,
    ),
    # A test on MolmoSpaces' pick tasks: objects whose name starts with "s" to MolmoBot, the rest to FLUX, so one run
    # serves both routes at once, as the v5 set's MolmoSpaces part does.
    'molmobot_flux_split_test': serve.override(
        model=routed_flux_model.override(molmobot_instruction=r'(?i:pick up) the s.*'), pipeline=flux_pipeline
    ),
    # Every session to one route: checks that the router changes nothing for that model.
    'pi05_only': serve.override(model=routed_model.override(molmobot_prefix='\0never'), pipeline=pipeline),
    'flux_only': serve.override(model=routed_flux_model.override(molmobot_prefix='\0never'), pipeline=flux_pipeline),
}


# These commands run no pi0.5, and their image carries no openpi data to fetch the tokenizer into.
FLUX_COMMANDS = (
    'molmobot_flux',
    'molmobot_flux_lab',
    'molmobot_flux_lab_flow3',
    'molmobot_flux_lab_flow3_flux3',
    'molmobot_flux_lab_flow3_sd',
    'molmobot_flux_lab_flow3_sd_h16',
    'molmobot_flux_lab_flow3_sd2',
    'molmobot_flux_lab_flow3_sd_adaptive',
    'molmobot_flux_lab_flow3_sd_tasktype',
    'molmobot_flux_lab_flow3_sd_adaptive_tasktype',
    'molmobot_flux_lab_flow3_sd_tasktype2',
    'molmobot_flux_lab_flow3_sd2_tasktype2',
    'molmobot_flux_lab_flow3_sd_tasktype2_fade8',
    'molmobot_flux_lab_flow3_sd_adaptive_tasktype2_fade8',
    'molmobot_flux_lab_flow3_sd_tasktype2_fade14',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h30',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15_mbft',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h15e88',
    'molmobot_flux_lab_flow3_sd_tasktype2_grip50h05',
    'molmobot_flux_split_test',
    'flux_only',
)


if __name__ == '__main__':
    init_logging()
    if len(sys.argv) < 2 or sys.argv[1] not in FLUX_COMMANDS:
        ensure_paligemma_tokenizer()
    with pos3.mirror():
        cfn.cli(COMMANDS)
