"""The router with the real MolmoBot and pi0.5 DROID codecs, on a DROID observation of each simulator."""

import numpy as np
import pytest

from positronic import keys
from positronic.offboard.spec import Model
from positronic.policy.codecs import ACTION
from positronic.vendors import flux3_action, molmobot, openpi
from positronic.vendors.flux3_action import codecs as flux_codecs
from positronic.vendors.molmobot import codecs as molmobot_codecs
from positronic.vendors.openpi import codecs as openpi_codecs
from positronic.vendors.router.model import Route, RoutedModel


class _Chunk(Model):
    """Returns a chunk of absolute joint targets, and keeps what the codec encoded."""

    def __init__(self, steps: int):
        self.steps = steps
        self.inputs: list[dict] = []

    def __call__(self, obs, *, session_id):
        self.inputs.append(obs)
        return [{ACTION: np.full(8, i / 100, dtype=np.float32)} for i in range(self.steps)]


def _observation(descriptor: str) -> dict:
    image = np.zeros((360, 640, 3), dtype=np.uint8)
    return {
        keys.DESCRIPTOR: descriptor,
        keys.JOINTS: np.zeros(7, dtype=np.float32),
        keys.GRIP: np.float32(0.0),
        keys.EXTERIOR_IMAGE: image,
        keys.EXTERIOR_IMAGE_2: image,
        keys.WRIST_IMAGE: image,
        keys.TASK: 'put the cup in the bowl',
    }


@pytest.fixture
def setup():
    molmo, pi = _Chunk(12), _Chunk(15)
    router = RoutedModel(
        [
            Route('molmobot', molmo, molmobot_codecs.droid.instantiate()),
            Route('pi05', pi, openpi_codecs.droid_jointpos.instantiate(), skip_steps=4),
        ],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='pi05',
    )
    return router, molmo, pi


def test_molmospaces_encodes_for_molmobot(setup):
    router, molmo, pi = setup
    out = router(_observation('remote.molmo_spaces.droid'), session_id='a')
    assert len(out) == 12 and not pi.inputs
    encoded = molmo.inputs[0]
    assert len(encoded[molmobot.SHOULDERS]) == 2 and encoded[molmobot.STATE].shape == (8,)
    assert encoded[molmobot.TASK] == 'put the cup in the bowl'


def test_robolab_encodes_for_pi05(setup):
    router, molmo, pi = setup
    out = router(_observation('remote.robolab.droid'), session_id='b')
    assert len(out) == 11 and not molmo.inputs
    encoded = pi.inputs[0]
    assert encoded[openpi.EXTERIOR_IMAGE_LEFT].shape[:2] == (224, 224)
    assert encoded[openpi.PROMPT] == 'put the cup in the bowl'


def test_both_decode_to_joint_targets_under_the_same_impedance(setup):
    router, _, _ = setup
    molmo_out = router(_observation('remote.molmo_spaces.droid'), session_id='a')
    pi_out = router(_observation('remote.robolab.droid'), session_id='b')
    molmo_cmd, pi_cmd = molmo_out[0]['robot_command'], pi_out[0]['robot_command']
    assert set(molmo_out[0]) == set(pi_out[0]) == {'robot_command', 'target_grip'}
    assert type(molmo_cmd).__name__ == type(pi_cmd).__name__ == 'JointPosition'
    assert molmo_cmd.mode == pi_cmd.mode
    # pi0.5's first answer step is step 4 of its chunk: the client played the old chunk over 0 to 3.
    np.testing.assert_allclose(pi_cmd.positions, np.full(7, 0.04), rtol=1e-6)


@pytest.fixture
def flux_setup():
    molmo, flux = _Chunk(12), _Chunk(32)
    router = RoutedModel(
        [
            Route('molmobot', molmo, molmobot_codecs.droid.instantiate()),
            Route('flux', flux, flux_codecs.droid_3cam.instantiate(), skip_steps=4),
        ],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='flux',
    )
    return router, molmo, flux


@pytest.mark.parametrize('descriptor', ['remote.robolab.droid', ''])
def test_robolab_and_real_robot_encode_for_flux(flux_setup, descriptor):
    router, molmo, flux = flux_setup
    out = router(_observation(descriptor), session_id='b')
    assert len(out) == 28 and not molmo.inputs
    encoded = flux.inputs[0]
    for view in (flux3_action.WRIST_IMAGE, flux3_action.EXTERIOR_IMAGE_1, flux3_action.EXTERIOR_IMAGE_2):
        assert encoded[view].shape == (360, 640, 3)
    assert encoded[flux3_action.PROMPT] == 'put the cup in the bowl'


def test_molmobot_and_flux_decode_to_joint_targets_under_the_same_impedance(flux_setup):
    router, _, _ = flux_setup
    molmo_out = router(_observation('remote.molmo_spaces.droid'), session_id='a')
    flux_out = router(_observation('remote.robolab.droid'), session_id='b')
    molmo_cmd, flux_cmd = molmo_out[0]['robot_command'], flux_out[0]['robot_command']
    assert set(molmo_out[0]) == set(flux_out[0]) == {'robot_command', 'target_grip'}
    assert type(molmo_cmd).__name__ == type(flux_cmd).__name__ == 'JointPosition'
    assert molmo_cmd.mode == flux_cmd.mode
    np.testing.assert_allclose(flux_cmd.positions, np.full(7, 0.04), rtol=1e-6)
