"""MolmoBot codecs: the DROID action space, with the left shoulder view in either exterior slot."""

from typing import Any

import configuronic as cfn
import numpy as np

from positronic import keys
from positronic.cfg import codecs
from positronic.policy.codecs import Codec
from positronic.vendors import molmobot

# The finger joint position of the closed Robotiq gripper in MolmoSpaces. Positronic's grip is that position over
# this one, and MolmoBot reads the position itself.
GRIPPER_QPOS_CLOSED = 0.824033


def _image(key: str, inputs: dict[str, Any]) -> np.ndarray:
    frame = np.asarray(inputs[key])
    if frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError(f"Image '{key}' must be HWC with 3 channels, got {frame.shape}")
    return frame


class MolmoBotObservationCodec(Codec):
    """Encodes positronic observations into MolmoBot ``get_action_chunk`` inputs.

    Emits the ordered camera list ``[shoulder, wrist]`` (uint8 HWC RGB), the 8-D state
    ``[joint_positions(7), gripper finger qpos(1)]``, and the bare language task. MolmoBot normalizes the state and
    resizes the images itself.
    """

    def __init__(
        self,
        shoulder_camera: str = keys.EXTERIOR_IMAGE,
        wrist_camera: str = keys.WRIST_IMAGE,
        joint_key: str = keys.JOINTS,
        grip_key: str = keys.GRIP,
    ):
        self._cameras = (shoulder_camera, wrist_camera)
        self._joint_key = joint_key
        self._grip_key = grip_key

    def encode(self, inputs: dict[str, Any]) -> dict[str, Any]:
        joints = np.asarray(inputs[self._joint_key], dtype=np.float32).reshape(-1)
        grip = np.asarray(inputs[self._grip_key], dtype=np.float32).reshape(-1) * GRIPPER_QPOS_CLOSED
        return {
            molmobot.IMAGES: [_image(k, inputs) for k in self._cameras],
            molmobot.STATE: np.concatenate([joints, grip]).astype(np.float32),
            molmobot.TASK: inputs.get(keys.TASK, ''),
        }


molmobot_obs = cfn.Config(MolmoBotObservationCodec)

# The model returns absolute joint positions (7) + a grip of 0 (open) or 1 (closed), so the 8-vector decodes
# straight into a JointPosition command. ``tgt_*_key`` are training-only on AbsoluteJointsAction.
_action = codecs.absolute_joints_action.override(tgt_joints_key=keys.TARGET_JOINTS, tgt_grip_key=keys.TARGET_GRIP)

# MolmoSpaces runs the upstream eval at a 66 ms policy step.
droid = codecs.compose.override(
    obs=molmobot_obs, action=codecs.droid_execution.override(action=_action), training_fps=15.0
)
# The MolmoSpaces evals that serve both shoulder cameras draw their order once per run; this reads the left one second.
droid_exterior_2 = droid.override(**{'obs.shoulder_camera': keys.EXTERIOR_IMAGE_2})
