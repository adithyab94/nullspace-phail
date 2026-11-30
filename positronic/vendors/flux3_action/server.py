"""Serve FLUX 3 Action's DROID policy over positronic's session protocol.

The policy runs in Black Forest Labs' own interpreter, as `backend.py`, behind BFL's server on this machine.
`droid` sends one exterior view to the policy twice, and `droid_3cam` sends both exterior views.

Usage
  python -m positronic.vendors.flux3_action.server droid --model.flux_python=<BFL's python> \
      --model.checkpoint=black-forest-labs/flux-3-action-droid --model.revision=<commit> \
      --model.subfolder=variants/gd
"""

import logging
import subprocess
import time
from functools import partial
from pathlib import Path
from typing import Any

import configuronic as cfn
import numpy as np
from platform_client.policy_container import WARMUP_DEADLINE_S

from pimm.logging import init_logging
from positronic import keys
from positronic.offboard.roboarena import RoboarenaClient
from positronic.offboard.server import serve
from positronic.offboard.server_utils import wait_for_subprocess_ready, warmup
from positronic.offboard.spec import Model, PolicyDeployment
from positronic.policy import Sequential
from positronic.policy import keys as policy_keys
from positronic.policy.base import Obs
from positronic.policy.codecs import ACTION, Codec, ResizeMode, TransformImages
from positronic.policy.processors import ChunkedSchedule, DelayEstimate, RTCSchedule
from positronic.vendors import flux3_action
from positronic.vendors.flux3_action import codecs

BACKEND_SCRIPT = Path(__file__).with_name('backend.py')

logger = logging.getLogger(__name__)


class Flux3ActionModel(Model):
    """FLUX 3 Action behind BFL's server in a child process, which this model owns."""

    def __init__(self, backend: subprocess.Popen, port: int, meta: dict[str, Any]):
        self._backend = backend
        self._client = RoboarenaClient(port=port)
        self._meta = meta
        # Per session: calls, round trip seconds, longest round trip, backend milliseconds, longest backend call.
        self._latency: dict[str, list[float]] = {}

    def __call__(self, obs: Obs, *, session_id: str) -> list[dict[str, Any]]:
        start = time.monotonic()
        answer = self._client.infer(obs)
        elapsed = time.monotonic() - start
        backend_ms = float((answer.get('server_timing') or {}).get('infer_ms') or 0.0)
        latency = self._latency.setdefault(session_id, [0, 0.0, 0.0, 0.0, 0.0])
        latency[0] += 1
        latency[1] += elapsed
        latency[2] = max(latency[2], elapsed)
        latency[3] += backend_ms
        latency[4] = max(latency[4], backend_ms)
        return [{ACTION: action} for action in answer[flux3_action.ACTIONS]]

    def end_session(self, session_id: str) -> None:
        """Log the session's FLUX calls: the round trip to the backend, and the backend's own time within it."""
        if latency := self._latency.pop(session_id, None):
            calls, total, longest, backend_ms, backend_max = latency
            logger.info(
                f'Session {session_id}: FLUX {calls:.0f} calls, round trip mean {1000 * total / calls:.0f} ms '
                f'max {1000 * longest:.0f} ms, backend mean {backend_ms / calls:.0f} ms max {backend_max:.0f} ms'
            )

    def meta(self) -> dict[str, Any]:
        return self._meta

    def close(self) -> None:
        self._client.close()
        self._backend.terminate()
        try:
            self._backend.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._backend.kill()
            self._backend.wait()


def _exit_status(process: subprocess.Popen) -> tuple[bool, int | None]:
    code = process.poll()
    return code is not None, code


def _warm_observation() -> dict[str, Any]:
    """Black views, the arm at zero and the gripper open, as `codecs.droid` encodes them."""
    width, height = codecs.VIEW_SIZE
    view = np.zeros((height, width, 3), dtype=np.uint8)
    return codecs.droid.instantiate().encode({
        keys.WRIST_IMAGE: view,
        keys.EXTERIOR_IMAGE: view,
        keys.JOINTS: np.zeros(7),
        keys.GRIP: 0.0,
        keys.TASK: '',
    })


@cfn.config(revision=None, subfolder=None, backend_port=9000, cpu_text_encoder=False, num_inference_steps=None)
def flux3_action_model(
    checkpoint: str,
    revision: str | None,
    subfolder: str | None,
    flux_python: str,
    backend_port: int,
    cpu_text_encoder: bool,
    num_inference_steps: int | None,
) -> Model:
    """The policy package at `checkpoint`, served by `backend.py` in BFL's interpreter `flux_python`.

    `checkpoint` is a Hugging Face repository id, with a `revision` and a `subfolder`, or a local directory with
    neither. `cpu_text_encoder` keeps the text encoder (8.9 GB) off the GPU, for a GPU that serves another model too.
    `num_inference_steps` replaces the package's sampling steps (4 for the DROID packages); each step is one DiT pass.
    """
    # `-P` keeps this directory off the module path, so a positronic module here cannot shadow one of BFL's.
    command: list[str | Path] = [
        Path(flux_python),
        '-P',
        BACKEND_SCRIPT,
        '--checkpoint',
        checkpoint,
        '--port',
        str(backend_port),
    ]
    for flag, value in (('--revision', revision), ('--subfolder', subfolder)):
        if value is not None:
            command += [flag, value]
    if num_inference_steps is not None:
        command += ['--num-inference-steps', str(num_inference_steps)]
    if cpu_text_encoder:
        command.append('--cpu-text-encoder')
    backend = subprocess.Popen(command)
    meta = {
        policy_keys.CHECKPOINT_ID: checkpoint,
        policy_keys.TYPE: 'flux3_action',
        'revision': revision,
        'subfolder': subfolder,
        'cpu_text_encoder': cpu_text_encoder,
        'num_inference_steps': num_inference_steps,
    }
    model = Flux3ActionModel(backend, backend_port, meta)
    try:
        probe = RoboarenaClient(port=backend_port)
        wait_for_subprocess_ready(
            lambda: probe.probe() is None,
            partial(_exit_status, backend),
            'FLUX 3 Action backend',
            max_wait=WARMUP_DEADLINE_S,
        )
        warmup(model, _warm_observation())
    except Exception:
        model.close()
        raise
    return model


@cfn.config(codec=codecs.droid)
def pipeline(codec: Codec) -> PolicyDeployment:
    """The client plays each chunk whole, as BFL's DROID settings do, and `codec` runs on this server."""
    return PolicyDeployment(
        Sequential(ChunkedSchedule(codecs.FPS), TransformImages(*codecs.VIEW_SIZE, mode=ResizeMode.BOUND)), codec
    )


@cfn.config(codec=codecs.droid)
def rtc_pipeline(codec: Codec, call_after_sec: float) -> PolicyDeployment:
    """The client requests the next chunk ``call_after_sec`` into each chunk and switches at the action due on arrival.

    The model reads no prefix: the switch skips the actions whose time passed during the call.
    """
    schedule = RTCSchedule(codecs.FPS, call_after_sec, latency_estimate=DelayEstimate.max())
    return PolicyDeployment(Sequential(schedule, TransformImages(*codecs.VIEW_SIZE, mode=ResizeMode.BOUND)), codec)


COMMANDS = {
    'droid': serve.override(model=flux3_action_model, pipeline=pipeline),
    'droid_3cam': serve.override(model=flux3_action_model, pipeline=pipeline.override(codec=codecs.droid_3cam)),
    # A chunk holds 32 actions; a call each 20 steps leaves about 0.8 s for the call before the chunk ends.
    'droid_3cam_rtc20': serve.override(
        model=flux3_action_model,
        pipeline=rtc_pipeline.override(codec=codecs.droid_3cam, call_after_sec=20 / codecs.FPS),
    ),
}


if __name__ == '__main__':
    init_logging()
    cfn.cli(COMMANDS)
