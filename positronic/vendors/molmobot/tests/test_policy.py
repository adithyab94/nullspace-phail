import sys
import types

import numpy as np
import pytest

from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot
from positronic.vendors.molmobot import policy
from positronic.vendors.molmobot.policy import MolmoBotModel, limit_joint_steps


class _FakeAgent:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.calls = []
        self.chunk = np.zeros((16, 8), dtype=np.float32)

    def get_action_chunk(self, *, images, task_description, state):
        self.calls.append([int(img[0, 0, 0]) for img in images])
        return self.chunk


@pytest.fixture
def model(monkeypatch):
    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _FakeAgent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    return MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2)


def _obs(shoulder: int, wrist: int) -> dict:
    return {
        molmobot.IMAGES: [np.full((2, 2, 3), shoulder, np.uint8), np.full((2, 2, 3), wrist, np.uint8)],
        molmobot.STATE: np.zeros(8, dtype=np.float32),
        molmobot.TASK: 'pick up the mug',
    }


def test_the_model_refuses_to_load_without_cuda(monkeypatch):
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: False)

    with pytest.raises(RuntimeError, match='no CUDA GPU'):
        MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2)


def test_the_first_call_sends_the_current_frames_and_later_calls_add_the_previous_ones(model):
    model(_obs(1, 2), session_id='a')
    model(_obs(3, 4), session_id='a')

    assert model._agent.calls == [[1, 2], [1, 3, 2, 4]]


def test_sessions_keep_their_own_frames(model):
    model(_obs(1, 2), session_id='a')
    model(_obs(5, 6), session_id='b')
    model(_obs(3, 4), session_id='a')

    assert model._agent.calls[-1] == [1, 3, 2, 4]


def test_an_ended_session_starts_again_from_the_current_frames(model):
    model(_obs(1, 2), session_id='a')
    model.end_session('a')
    model(_obs(3, 4), session_id='a')

    assert model._agent.calls[-1] == [3, 4]


def test_the_gripper_closes_above_the_actuator_midpoint(model):
    model._agent.chunk[:, 7] = np.linspace(0, 255, 16)

    actions = model(_obs(1, 2), session_id='a')

    grips = [a[ACTION][7] for a in actions]
    assert grips == [0.0] * 8 + [1.0] * 8


def test_each_step_moves_each_joint_at_most_the_limit():
    targets = np.array([[1.0, 0.1, 0, 0, 0, 0, 0]] * 3)

    limited = limit_joint_steps(targets, np.zeros(7), max_delta=0.2)

    np.testing.assert_allclose(limited[:, 0], [0.2, 0.4, 0.6])
    np.testing.assert_allclose(limited[:, 1], [0.02, 0.04, 0.06])


def test_steps_within_the_limit_pass_unchanged():
    targets = np.array([[0.1] * 7, [0.2] * 7])

    np.testing.assert_allclose(limit_joint_steps(targets, np.zeros(7), max_delta=0.2), targets)


def test_the_upstream_wrapper_gets_the_checkpoint_and_the_state_mode(model):
    assert model._agent.kwargs == {
        'checkpoint_path': '/opt/molmobot-droid',
        'num_flow_steps': None,
        'states_mode': 'cross_attn',
    }
