import numpy as np
import pytest

from positronic import keys
from positronic.drivers.roboarm import command
from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot
from positronic.vendors.molmobot.codecs import GRIPPER_QPOS_CLOSED, droid, droid_exterior_2


def _obs() -> dict:
    return {
        keys.JOINTS: np.arange(7, dtype=np.float64),
        keys.GRIP: 0.5,
        keys.EXTERIOR_IMAGE: np.full((4, 4, 3), 1, dtype=np.uint8),
        keys.EXTERIOR_IMAGE_2: np.full((4, 4, 3), 2, dtype=np.uint8),
        keys.WRIST_IMAGE: np.full((4, 4, 3), 3, dtype=np.uint8),
        keys.TASK: 'pick up the mug',
    }


def test_droid_sends_the_first_exterior_view_then_the_wrist():
    encoded = droid.instantiate().encode(_obs())

    assert [int(img[0, 0, 0]) for img in encoded[molmobot.IMAGES]] == [1, 3]
    assert encoded[molmobot.TASK] == 'pick up the mug'


def test_droid_exterior_2_sends_the_second_exterior_view_then_the_wrist():
    encoded = droid_exterior_2.instantiate().encode(_obs())

    assert [int(img[0, 0, 0]) for img in encoded[molmobot.IMAGES]] == [2, 3]


def test_the_state_carries_the_finger_joint_position_of_the_grip():
    encoded = droid.instantiate().encode(_obs())

    expected = np.append(np.arange(7), 0.5 * GRIPPER_QPOS_CLOSED).astype(np.float32)
    np.testing.assert_allclose(encoded[molmobot.STATE], expected)


def test_the_action_decodes_into_a_joint_command_and_a_grip():
    vector = np.append(np.arange(7), 1.0).astype(np.float32)

    decoded = droid.instantiate().decode({ACTION: vector})

    assert isinstance(decoded[keys.ROBOT_COMMAND], command.JointPosition)
    np.testing.assert_array_equal(decoded[keys.ROBOT_COMMAND].positions, np.arange(7))
    assert decoded[keys.TARGET_GRIP] == pytest.approx(1.0)
