import numpy as np
import pytest

from positronic import keys
from positronic.drivers.roboarm import command
from positronic.policy import keys as policy_keys
from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot
from positronic.vendors.molmobot.codecs import GRIPPER_QPOS_CLOSED, droid, droid_exterior, droid_exterior_2


def _obs() -> dict:
    return {
        keys.JOINTS: np.arange(7, dtype=np.float64),
        keys.GRIP: 0.5,
        keys.EXTERIOR_IMAGE: np.full((4, 4, 3), 1, dtype=np.uint8),
        keys.EXTERIOR_IMAGE_2: np.full((4, 4, 3), 2, dtype=np.uint8),
        keys.WRIST_IMAGE: np.full((4, 4, 3), 3, dtype=np.uint8),
        keys.TASK: 'pick up the mug',
    }


def _shoulders(encoded: dict) -> list[int]:
    return [int(img[0, 0, 0]) for img in encoded[molmobot.SHOULDERS]]


def test_droid_sends_both_exterior_views_as_shoulder_candidates_and_the_wrist():
    encoded = droid.instantiate().encode(_obs())

    assert _shoulders(encoded) == [1, 2]
    assert int(encoded[molmobot.WRIST][0, 0, 0]) == 3
    assert encoded[molmobot.TASK] == 'pick up the mug'


def test_droid_sends_the_one_exterior_view_an_observation_carries():
    obs = _obs()
    del obs[keys.EXTERIOR_IMAGE_2]

    assert _shoulders(droid.instantiate().encode(obs)) == [1]


def test_droid_refuses_an_observation_without_a_shoulder_view():
    obs = _obs()
    del obs[keys.EXTERIOR_IMAGE], obs[keys.EXTERIOR_IMAGE_2]

    with pytest.raises(KeyError, match='No shoulder view'):
        droid.instantiate().encode(obs)


@pytest.mark.parametrize(('codec', 'expected'), [(droid_exterior, [1]), (droid_exterior_2, [2])])
def test_the_pinned_codecs_send_one_exterior_view(codec, expected):
    assert _shoulders(codec.instantiate().encode(_obs())) == expected


def test_droid_ignores_the_rtc_context_of_an_rtc_schedule():
    obs = _obs()
    rtc = {
        policy_keys.RTC.ACTION_PREFIX: {
            policy_keys.RTC.PREFIX_ACTIONS: [{'joints': np.zeros(7)}],
            policy_keys.RTC.CHUNK_OFFSET_SEC: 0.5,
            policy_keys.RTC.OBSERVATION_OFFSET_SEC: 0.0,
        },
        policy_keys.RTC.ESTIMATED_LATENCY_SEC: 0.2,
        policy_keys.RTC.MEASURED_LATENCY_SEC: 0.2,
    }
    plain, with_rtc = droid.instantiate().encode(obs), droid.instantiate().encode({**obs, **rtc})

    assert plain.keys() == with_rtc.keys()
    np.testing.assert_array_equal(plain[molmobot.STATE], with_rtc[molmobot.STATE])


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
