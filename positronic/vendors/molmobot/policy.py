from typing import Any

import numpy as np
import torch

from positronic.offboard.spec import Model
from positronic.policy import keys as policy_keys
from positronic.policy.base import Obs
from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot

# MolmoBot-DROID takes the left shoulder view and the wrist view, as MolmoSpaces renders them.
_NUM_VIEWS = 2
_IMAGE_SIZE = (368, 640)
STATE_DIM = 8  # [joint_positions(7), gripper finger qpos(1)]
_ARM_DOF = 7
# The checkpoint predicts the Robotiq actuator command in [0, 255]; the upstream eval closes above the midpoint.
_GRIPPER_CLOSE_THRESHOLD = 128.0
# The upstream eval scales each step's joint motion down to at most this many radians on any joint.
DEFAULT_MAX_JOINT_DELTA = 0.2


def warm_observation() -> dict[str, Any]:
    """Zero-filled inputs one inference can run on, so the model's first-call cost is paid before it serves."""
    return {
        molmobot.IMAGES: [np.zeros((*_IMAGE_SIZE, 3), dtype=np.uint8) for _ in range(_NUM_VIEWS)],
        molmobot.STATE: np.zeros(STATE_DIM, dtype=np.float32),
        molmobot.TASK: '',
    }


def limit_joint_steps(joints: np.ndarray, start: np.ndarray, max_delta: float) -> np.ndarray:
    """``joints`` with each step's motion from the step before, ``start`` first, scaled down to ``max_delta``."""
    out = np.empty_like(joints)
    previous = start
    for t, target in enumerate(joints):
        delta = target - previous
        scale = np.max(np.abs(delta)) / max_delta
        previous = previous + delta / scale if scale > 1 else target
        out[t] = previous
    return out


class MolmoBotModel(Model):
    """MolmoBot-DROID through its upstream ``SynthManipMolmoInferenceWrapper``.

    The checkpoint reads two frames of each view, the current one and the one ``obs_step_delta`` steps before. The
    client executes ``obs_step_delta`` steps of each chunk, so the frames of a session's previous call are those
    frames. The first call of a session sends the current frames alone, as the upstream eval does.
    """

    def __init__(self, checkpoint_dir: str, *, num_flow_steps: int | None = None, max_joint_delta: float):
        # The wrapper falls back to the CPU without CUDA, and a 5B model there serves too slowly to act.
        if not torch.cuda.is_available():
            raise RuntimeError('MolmoBot found no CUDA GPU.')
        # The upstream `olmo` package is no positronic dependency: the image puts it on PYTHONPATH.
        from olmo.models.molmobot.inference_wrapper import SynthManipMolmoInferenceWrapper  # noqa: PLC0415

        self._agent = SynthManipMolmoInferenceWrapper(
            checkpoint_path=checkpoint_dir, num_flow_steps=num_flow_steps, states_mode='cross_attn'
        )
        self._max_joint_delta = max_joint_delta
        self._previous_frames: dict[str, list[np.ndarray]] = {}
        checkpoint_id = checkpoint_dir.rstrip('/').split('/')[-1]
        self._meta = {
            policy_keys.TYPE: 'molmobot',
            'checkpoint_dir': checkpoint_dir,
            policy_keys.CHECKPOINT_ID: checkpoint_id,
        }

    def __call__(self, obs: Obs, *, session_id: str) -> list[dict[str, Any]]:
        frames = list(obs[molmobot.IMAGES])
        previous = self._previous_frames.get(session_id)
        # Upstream order: per view, oldest frame first.
        images = [f for pair in zip(previous, frames, strict=True) for f in pair] if previous else frames
        state = np.asarray(obs[molmobot.STATE], dtype=np.float32)
        chunk = self._agent.get_action_chunk(images=images, task_description=obs.get(molmobot.TASK, ''), state=state)
        self._previous_frames[session_id] = frames

        joints = limit_joint_steps(chunk[:, :_ARM_DOF].astype(np.float64), state[:_ARM_DOF], self._max_joint_delta)
        grip = (chunk[:, _ARM_DOF] > _GRIPPER_CLOSE_THRESHOLD).astype(np.float64)
        return [{ACTION: np.append(j, g)} for j, g in zip(joints, grip, strict=True)]

    def end_session(self, session_id: str) -> None:
        self._previous_frames.pop(session_id, None)

    def meta(self) -> dict[str, Any]:
        return self._meta

    def close(self):
        if self._agent is not None:
            del self._agent
            self._agent = None
            self._previous_frames.clear()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
