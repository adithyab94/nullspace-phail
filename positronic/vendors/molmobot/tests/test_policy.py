import sys
import types

import numpy as np
import pytest

# The shoulder-camera classifier runs on torch, which the core test environment does not install.
pytest.importorskip('torch')

from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot
from positronic.vendors.molmobot import policy
from positronic.vendors.molmobot.policy import MolmoBotModel, ShoulderSide, limit_joint_steps


class _FakeAgent:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.calls = []
        self.chunk = np.zeros((16, 8), dtype=np.float32)

    def get_action_chunk(self, *, images, task_description, state):
        self.calls.append([int(img[0, 0, 0]) for img in images])
        return self.chunk


class _FakeSide:
    """Scores a view by its first pixel, so the brightest candidate is the left one."""

    def __init__(self):
        self.calls = 0

    def scores(self, views):
        self.calls += 1
        return np.array([float(v[0, 0, 0]) for v in views])


@pytest.fixture
def side():
    return _FakeSide()


@pytest.fixture
def model(monkeypatch, side):
    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _FakeAgent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    return MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=side)


def _obs(shoulder: int, wrist: int, other_shoulder: int | None = None) -> dict:
    shoulders = [np.full((2, 2, 3), shoulder, np.uint8)]
    if other_shoulder is not None:
        shoulders.append(np.full((2, 2, 3), other_shoulder, np.uint8))
    return {
        molmobot.SHOULDERS: shoulders,
        molmobot.WRIST: np.full((2, 2, 3), wrist, np.uint8),
        molmobot.STATE: np.zeros(8, dtype=np.float32),
        molmobot.TASK: 'pick up the mug',
    }


def test_the_model_refuses_to_load_without_cuda(monkeypatch):
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: False)

    with pytest.raises(RuntimeError, match='no CUDA GPU'):
        MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=None)


def test_the_first_call_sends_the_current_frames_and_later_calls_add_the_previous_ones(model):
    model(_obs(1, 2), session_id='a')
    model(_obs(3, 4), session_id='a')

    assert model._agent.calls == [[1, 2], [1, 3, 2, 4]]


def test_a_frame_lag_sends_the_frames_of_that_many_calls_back(monkeypatch, side):
    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _FakeAgent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    lagged = MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=side, frame_lag=2)

    for shoulder in (1, 3, 5, 7):
        lagged(_obs(shoulder, shoulder + 1), session_id='a')

    assert lagged._agent.calls == [[1, 2], [1, 3, 2, 4], [1, 5, 2, 6], [3, 7, 4, 8]]


def test_no_frame_lag_sends_the_current_frames_alone(monkeypatch, side):
    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _FakeAgent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    current = MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=side, frame_lag=0)

    current(_obs(1, 2), session_id='a')
    current(_obs(3, 4), session_id='a')

    assert current._agent.calls == [[1, 2], [3, 4]]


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


@pytest.mark.parametrize(('first', 'second', 'served'), [(9, 1, 9), (1, 9, 9)])
def test_the_model_serves_the_shoulder_view_scored_left(model, first, second, served):
    model(_obs(first, 2, other_shoulder=second), session_id='a')

    assert model._agent.calls == [[served, 2]]


def test_a_session_keeps_the_shoulder_slot_its_first_call_chose(model, side):
    model(_obs(1, 2, other_shoulder=9), session_id='a')
    model(_obs(8, 4, other_shoulder=3), session_id='a')

    assert side.calls == 1
    assert model._agent.calls[-1] == [9, 3, 2, 4]


def test_an_ended_session_chooses_its_shoulder_again(model, side):
    model(_obs(1, 2, other_shoulder=9), session_id='a')
    model.end_session('a')
    model(_obs(8, 4, other_shoulder=3), session_id='a')

    assert side.calls == 2
    assert model._agent.calls[-1] == [8, 4]


def test_one_shoulder_view_is_served_without_scoring(model, side):
    model(_obs(1, 2), session_id='a')

    assert side.calls == 0


def test_the_gripper_closes_above_the_actuator_midpoint(model):
    model._agent.chunk[:, 7] = np.linspace(0, 255, 16)

    actions = model(_obs(1, 2), session_id='a')

    grips = [a[ACTION][7] for a in actions]
    assert grips == [0.0] * 8 + [1.0] * 8


def test_skipped_steps_leave_the_rest_of_the_chunk(monkeypatch, side):
    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _FakeAgent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    skipping = MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=side, skip_steps=4)
    skipping._agent.chunk[:, 0] = np.arange(16) * 0.1

    actions = skipping(_obs(1, 2), session_id='a')

    assert len(actions) == 12
    assert actions[0][ACTION][0] == pytest.approx(0.4)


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


def test_the_shipped_shoulder_side_head_scores_each_view():
    side = ShoulderSide(backbone_path=None)
    views = [np.zeros((368, 640, 3), np.uint8), np.full((368, 640, 3), 255, np.uint8)]

    assert side.scores(views).shape == (2,)


def test_an_action_expert_replaces_the_weights_it_holds(monkeypatch, tmp_path):
    class _Net(policy.torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.expert = policy.torch.nn.Linear(2, 2)
            self.llm = policy.torch.nn.Linear(2, 2)

    class _Agent(_FakeAgent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.model = _Net()

    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _Agent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    path = tmp_path / 'action_expert.pt'
    policy.torch.save({'expert.weight': policy.torch.ones(2, 2)}, path)

    tuned = MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=None, action_expert=str(path))

    assert policy.torch.equal(tuned._agent.model.expert.weight, policy.torch.ones(2, 2))
    assert not policy.torch.equal(tuned._agent.model.llm.weight, policy.torch.ones(2, 2))


def test_an_action_expert_with_unknown_weights_fails_to_load(monkeypatch, tmp_path):
    class _Agent(_FakeAgent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.model = policy.torch.nn.Linear(2, 2)

    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _Agent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)
    path = tmp_path / 'action_expert.pt'
    policy.torch.save({'other.weight': policy.torch.ones(2, 2)}, path)

    with pytest.raises(ValueError, match='does not have'):
        MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=None, action_expert=str(path))


class _FlowModel:
    """The parts of a MolmoBot model that `generate_actions` reads, with a velocity of zero."""

    config = types.SimpleNamespace(flow_matching_num_steps=4, action_horizon=16, action_dim=8, states_mode='cross_attn')

    def __init__(self):
        self.generate_actions = None

    def _get_encoder_attention_mask(self, input_ids, attention_mask):
        return None

    def _run_backbone(self, **kwargs):
        return None, [policy.torch.zeros(1, 3, 4)]

    def _select_layer_states(self, layer_states):
        return layer_states

    def adapt_state_based_on_mode(self, states):
        return states

    def action_expert(self, trajectory, t, layer_states, **kwargs):
        return policy.torch.zeros_like(trajectory)


@pytest.mark.parametrize('noise_scale', [0.0, 0.5, 1.0])
def test_the_noise_scale_multiplies_the_initial_flow_noise(noise_scale):
    generate = policy.scaled_noise_generate_actions(_FlowModel(), noise_scale)

    seeded = policy.torch.Generator().manual_seed(3)
    actions = generate(input_ids=None, states=policy.torch.zeros(1, 8), generator=seeded)

    expected = noise_scale * policy.torch.randn((1, 16, 8), generator=policy.torch.Generator().manual_seed(3))
    assert policy.torch.allclose(actions, expected)


@pytest.mark.parametrize('noise_scale, replaced', [(1.0, False), (0.5, True)])
def test_only_a_noise_scale_other_than_one_replaces_the_flow_sampling(monkeypatch, noise_scale, replaced):
    class _Agent(_FakeAgent):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.model = _FlowModel()

    wrapper = types.ModuleType('olmo.models.molmobot.inference_wrapper')
    wrapper.SynthManipMolmoInferenceWrapper = _Agent
    monkeypatch.setitem(sys.modules, 'olmo.models.molmobot.inference_wrapper', wrapper)
    monkeypatch.setattr(policy.torch.cuda, 'is_available', lambda: True)

    scaled = MolmoBotModel('/opt/molmobot-droid', max_joint_delta=0.2, shoulder_side=None, noise_scale=noise_scale)

    assert (scaled._agent.model.generate_actions is not None) == replaced
