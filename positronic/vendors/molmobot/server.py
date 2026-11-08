import logging

import configuronic as cfn
import torch

from pimm.logging import init_logging
from positronic.offboard.server import serve
from positronic.offboard.server_utils import warmup
from positronic.offboard.spec import Model, PolicyDeployment
from positronic.policy import Codec, Sequential
from positronic.policy.codecs import ResizeMode, TransformImages
from positronic.policy.processors import ChunkedSchedule, ConstantDuration, DelayEstimate, RTCSchedule
from positronic.vendors.molmobot import codecs as molmobot_codecs
from positronic.vendors.molmobot.policy import DEFAULT_MAX_JOINT_DELTA, MolmoBotModel, ShoulderSide, warm_observation

logger = logging.getLogger(__name__)

DEFAULT_CHECKPOINT_DIR = '/opt/molmobot-droid'
# The ImageNet ResNet-18 of torchvision, which the shoulder side head reads the features of.
DEFAULT_SIDE_BACKBONE = '/opt/resnet18/resnet18-f37072fd.pth'
# The trained weights of an open and close fine-tune, which `nullspace/finetune` makes.
FINETUNE_ACTION_EXPERT = '/opt/molmobot-ft/action_expert.pt'


@cfn.config(
    checkpoint_dir=DEFAULT_CHECKPOINT_DIR,
    num_flow_steps=None,
    max_joint_delta=DEFAULT_MAX_JOINT_DELTA,
    side_backbone=DEFAULT_SIDE_BACKBONE,
    frame_lag=1,
    skip_steps=0,
    action_expert=None,
    noise_scale=1.0,
)
def molmobot_model(
    checkpoint_dir: str,
    num_flow_steps: int | None,
    max_joint_delta: float,
    side_backbone: str | None,
    frame_lag: int,
    skip_steps: int,
    action_expert: str | None,
    noise_scale: float,
) -> Model:
    """One MolmoBot checkpoint directory (``config.yaml`` + ``model.pt``), in process.

    ``side_backbone=None`` serves the first shoulder view the codec sends. ``frame_lag`` is how many calls back the
    frames of ``obs_step_delta`` steps before were taken: 8 divided by the steps the pipeline executes of each chunk.
    ``skip_steps`` drops the steps of each chunk that a pipeline's ``inference_lead_sec`` plays the old chunk over.
    ``action_expert`` replaces the weights of the checkpoint that a fine-tune trained. ``noise_scale`` multiplies the
    noise that flow matching starts from.
    """
    logger.info(f'Loading MolmoBot checkpoint {checkpoint_dir}')
    # Without CUDA the model refuses to load, and says so; the side head must not fail first.
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    side = ShoulderSide(side_backbone, device=device) if side_backbone is not None else None
    policy = MolmoBotModel(
        checkpoint_dir,
        num_flow_steps=num_flow_steps,
        max_joint_delta=max_joint_delta,
        shoulder_side=side,
        frame_lag=frame_lag,
        skip_steps=skip_steps,
        action_expert=action_expert,
        noise_scale=noise_scale,
    )
    warmup(policy, warm_observation())
    return policy


# The checkpoint predicts 16 steps and reads the frames 8 steps back; the upstream eval executes 8 of each chunk.
# The eval charges inference time to the episode: `inference_lead_sec` requests the next chunk that long before the
# one in play ends, so the arm keeps moving while the model infers.
@cfn.config(codec=molmobot_codecs.droid)
def pipeline(
    codec: Codec,
    fps: float = 15.0,
    horizon_sec: float | None = 8 / 15,
    inference_lead_sec: float = 0.0,
    compress_images: bool = False,
):
    schedule = ChunkedSchedule(fps, horizon_sec, inference_lead=ConstantDuration(inference_lead_sec))
    return PolicyDeployment(
        Sequential(schedule, TransformImages(640, 640, mode=ResizeMode.BOUND)), codec, compress_images=compress_images
    )


# The client executes the old chunk until the answer arrives, then switches at the action due now: the skip follows
# the latency of each call, so the model skips no steps. The model reads no prefix.
@cfn.config(codec=molmobot_codecs.droid)
def rtc_pipeline(codec: Codec, fps: float, call_after_sec: float, compress_images: bool = False):
    schedule = RTCSchedule(fps, call_after_sec, latency_estimate=DelayEstimate.max())
    return PolicyDeployment(
        Sequential(schedule, TransformImages(640, 640, mode=ResizeMode.BOUND)), codec, compress_images=compress_images
    )


droid = pipeline
droid_exterior = pipeline.override(codec=molmobot_codecs.droid_exterior)
droid_exterior_2 = pipeline.override(codec=molmobot_codecs.droid_exterior_2)
# Replans after 4 steps, so the frames of 8 steps before are those of two calls back.
droid_replan4 = pipeline.override(horizon_sec=4 / 15)
# Requests each chunk 4 steps before the one in play ends, and drops the 4 steps the old chunk covers.
droid_lead4 = pipeline.override(inference_lead_sec=4 / 15)
# Up to 12 episodes share the GPU, and a saturated server moves the arm for the steps of each chunk over the time
# of 12 calls: executing 12 or all 16 steps of a chunk moves it longer for the same compute.
droid_h12 = pipeline.override(horizon_sec=12 / 15)
droid_h16 = pipeline.override(horizon_sec=16 / 15)
# Executes whole chunks and requests the next one 4 or 6 steps early; the model drops the steps that overlap.
droid_h16_lead4 = pipeline.override(horizon_sec=16 / 15, inference_lead_sec=4 / 15)
droid_h16_lead6 = pipeline.override(horizon_sec=16 / 15, inference_lead_sec=6 / 15)
# The lead6 schedule in steps on a faster clock: each command keeps its joint target and comes sooner, so the arm
# moves fps / 15 as fast as in training.
droid_h16_lead6_fps20 = pipeline.override(fps=20.0, horizon_sec=16 / 20, inference_lead_sec=6 / 20)
droid_h16_lead6_fps25 = pipeline.override(fps=25.0, horizon_sec=16 / 25, inference_lead_sec=6 / 25)
droid_h16_lead6_fps17_5 = pipeline.override(fps=17.5, horizon_sec=16 / 17.5, inference_lead_sec=6 / 17.5)
droid_h16_lead6_fps22_5 = pipeline.override(fps=22.5, horizon_sec=16 / 22.5, inference_lead_sec=6 / 22.5)
droid_h16_lead6_fps30 = pipeline.override(fps=30.0, horizon_sec=16 / 30, inference_lead_sec=6 / 30)
droid_h16_lead6_fps16_25 = pipeline.override(fps=16.25, horizon_sec=16 / 16.25, inference_lead_sec=6 / 16.25)
droid_h16_lead6_fps18_75 = pipeline.override(fps=18.75, horizon_sec=16 / 18.75, inference_lead_sec=6 / 18.75)
# A call each 10 steps, as lead6 calls at step 10 of 16; a call each 12 steps makes fewer calls.
droid_rtc10_fps17_5 = rtc_pipeline.override(fps=17.5, call_after_sec=10 / 17.5)
droid_rtc12_fps17_5 = rtc_pipeline.override(fps=17.5, call_after_sec=12 / 17.5)
droid_h16_lead4_fps17_5 = pipeline.override(fps=17.5, horizon_sec=16 / 17.5, inference_lead_sec=4 / 17.5)


# The empty key is the default command, so a no-argument launch starts the server.
COMMANDS = {
    **{k: serve.override(model=molmobot_model, pipeline=droid) for k in ('', 'serve', 'droid')},
    'droid_exterior': serve.override(model=molmobot_model, pipeline=droid_exterior),
    'droid_exterior_2': serve.override(model=molmobot_model, pipeline=droid_exterior_2),
    'droid_replan4': serve.override(model=molmobot_model.override(frame_lag=2), pipeline=droid_replan4),
    'droid_flow20': serve.override(model=molmobot_model.override(num_flow_steps=20), pipeline=droid),
    'droid_lead4': serve.override(model=molmobot_model.override(skip_steps=4), pipeline=droid_lead4),
    'droid_flow5': serve.override(model=molmobot_model.override(num_flow_steps=5), pipeline=droid),
    'droid_flow3': serve.override(model=molmobot_model.override(num_flow_steps=3), pipeline=droid),
    'droid_lead4_flow5': serve.override(
        model=molmobot_model.override(skip_steps=4, num_flow_steps=5), pipeline=droid_lead4
    ),
    'droid_h12_flow5': serve.override(model=molmobot_model.override(num_flow_steps=5), pipeline=droid_h12),
    # The frames of the call before are 12 or 16 steps old, not the 8 of training; `frame_lag=0` sends none.
    'droid_h16_flow5': serve.override(model=molmobot_model.override(num_flow_steps=5), pipeline=droid_h16),
    'droid_h16_flow5_nohist': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0), pipeline=droid_h16
    ),
    'droid_h12_flow5_nohist': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0), pipeline=droid_h12
    ),
    'droid_h16_flow5_nohist_lead4': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=4), pipeline=droid_h16_lead4
    ),
    'droid_h16_flow5_nohist_lead6': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6
    ),
    'droid_h16_flow5_nohist_lead6_fps20': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps20
    ),
    'droid_h16_flow5_nohist_lead6_fps25': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps25
    ),
    'droid_h16_flow5_nohist_lead6_fps17_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps17_5
    ),
    'droid_h16_flow5_nohist_lead6_fps22_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps22_5
    ),
    'droid_h16_flow5_nohist_lead6_fps30': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps30
    ),
    'droid_h16_flow5_nohist_lead6_fps16_25': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps16_25
    ),
    'droid_h16_flow5_nohist_lead6_fps18_75': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6), pipeline=droid_h16_lead6_fps18_75
    ),
    'droid_h16_flow5_nohist_lead6_fps17_5_noise0': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6, noise_scale=0.0),
        pipeline=droid_h16_lead6_fps17_5,
    ),
    'droid_h16_flow5_nohist_lead6_fps17_5_noise0_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6, noise_scale=0.5),
        pipeline=droid_h16_lead6_fps17_5,
    ),
    'droid_h16_flow5_nohist_lead6_fps17_5_noise0_75': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=6, noise_scale=0.75),
        pipeline=droid_h16_lead6_fps17_5,
    ),
    'droid_h16_flow5_nohist_lead4_fps17_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=4), pipeline=droid_h16_lead4_fps17_5
    ),
    'droid_ft_h16_flow5_nohist_lead6_fps17_5': serve.override(
        model=molmobot_model.override(
            num_flow_steps=5, frame_lag=0, skip_steps=6, action_expert=FINETUNE_ACTION_EXPERT
        ),
        pipeline=droid_h16_lead6_fps17_5,
    ),
    'droid_h16_flow5_nohist_rtc10_fps17_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0), pipeline=droid_rtc10_fps17_5
    ),
    'droid_h16_flow5_nohist_rtc12_fps17_5': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0), pipeline=droid_rtc12_fps17_5
    ),
    # Replans every 8 steps, as the upstream eval does, without the frames of the call before.
    'droid_lead4_flow5_nohist': serve.override(
        model=molmobot_model.override(num_flow_steps=5, frame_lag=0, skip_steps=4), pipeline=droid_lead4
    ),
    'droid_h16_flow3_nohist_lead4': serve.override(
        model=molmobot_model.override(num_flow_steps=3, frame_lag=0, skip_steps=4), pipeline=droid_h16_lead4
    ),
}


if __name__ == '__main__':
    init_logging()
    cfn.cli(COMMANDS)
