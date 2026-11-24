"""MolmoBot for MolmoSpaces sessions, pi0.5 DROID for every other session, in one server.

MolmoBot was trained on MolmoSpaces and leads there; on RoboLab and the real robot it scores far below pi0.5. Both
models run on one GPU: MolmoBot in this process (torch), pi0.5 in openpi's ``serve_policy.py`` subprocess (JAX, which
does not preallocate). The client stack is the same for every session, because the server sends it before the first
observation: both models speak joint positions at 15 Hz, and the client requests each chunk ``LEAD_STEPS`` early.
"""

import configuronic as cfn
import pos3

from pimm.logging import init_logging
from positronic.offboard.server import serve
from positronic.offboard.spec import PolicyDeployment
from positronic.policy import Sequential
from positronic.policy.codecs import ResizeMode, TransformImages
from positronic.policy.processors import ChunkedSchedule, ConstantDuration
from positronic.vendors.molmobot import codecs as molmobot_codecs
from positronic.vendors.molmobot.server import molmobot_model
from positronic.vendors.openpi import codecs as openpi_codecs
from positronic.vendors.openpi import ensure_paligemma_tokenizer
from positronic.vendors.openpi.server import openpi_model
from positronic.vendors.router.model import Route, RoutedModel

MOLMO_SPACES = 'remote.molmo_spaces.'
FPS = 15.0
# Both checkpoints predict at 15 Hz: MolmoBot 16 steps, pi0.5 DROID jointpos 15. A request 4 steps before the chunk
# in play ends keeps the arm moving while the model infers; each model drops the 4 steps that the old chunk covers.
LEAD_STEPS = 4
PI05_CHECKPOINTS_DIR = '/opt/positronic/checkpoints/pi05_droid_jointpos'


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
        [
            Route('molmobot', molmobot, molmobot_codec),
            Route('pi05', pi05, pi05_codec, skip_steps=pi05_skip_steps),
        ],
        prefixes={molmobot_prefix: 'molmobot'},
        default='pi05',
    )


@cfn.config(fps=FPS, horizon_sec=16 / FPS, inference_lead_sec=LEAD_STEPS / FPS, compress_images=True)
def pipeline(fps: float, horizon_sec: float, inference_lead_sec: float, compress_images: bool):
    """The client stack every session gets. No server codec: each route encodes with its own.

    Frames go as JPEG (quality 90), which the real robot needs: raw frames make each call there 1.2 to 4.6 s slower.
    Each route's codec resizes the frames for its model.
    """
    schedule = ChunkedSchedule(fps, horizon_sec, inference_lead=ConstantDuration(inference_lead_sec))
    return PolicyDeployment(
        Sequential(schedule, TransformImages(640, 640, mode=ResizeMode.BOUND)), None, compress_images=compress_images
    )


COMMANDS = {
    **{k: serve.override(model=routed_model, pipeline=pipeline) for k in ('', 'serve', 'molmobot_pi05')},
    # Every session to one route: checks that the router changes nothing for that model.
    'pi05_only': serve.override(model=routed_model.override(molmobot_prefix='\0never'), pipeline=pipeline),
}


if __name__ == '__main__':
    init_logging()
    ensure_paligemma_tokenizer()
    with pos3.mirror():
        cfn.cli(COMMANDS)
