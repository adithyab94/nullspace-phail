import pytest

from positronic import keys
from positronic.offboard.spec import Model
from positronic.vendors.router.instructions import GENERATED_INSTRUCTION
from positronic.vendors.router.model import Route, RoutedModel


class _FakeModel(Model):
    def __init__(self, name: str, steps: int):
        self.name = name
        self.steps = steps
        self.calls: list[tuple[dict, str]] = []
        self.ended: list[str] = []
        self.closed = False

    def __call__(self, obs, *, session_id):
        self.calls.append((obs, session_id))
        return [{'step': i, 'model': self.name} for i in range(self.steps)]

    def end_session(self, session_id):
        self.ended.append(session_id)

    def meta(self):
        return {'type': self.name}

    def close(self):
        self.closed = True


class _FakeCodec:
    """Tags what it encodes and decodes with its name, so a test sees which codec ran."""

    def __init__(self, name: str):
        self.name = name
        self.meta = {'codec': name}

    def wrap(self, function):
        def call(obs):
            result = function({**dict(obs), 'encoded_by': self.name})
            return [{**a, 'decoded_by': self.name} for a in result]

        return call


@pytest.fixture
def models():
    return _FakeModel('molmobot', 16), _FakeModel('pi05', 15)


@pytest.fixture
def router(models):
    molmo, pi = models
    return RoutedModel(
        [Route('molmobot', molmo, _FakeCodec('molmobot')), Route('pi05', pi, _FakeCodec('pi05'), skip_steps=4)],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='pi05',
    )


def test_molmospaces_session_goes_to_molmobot(router, models):
    molmo, pi = models
    out = router({keys.DESCRIPTOR: 'remote.molmo_spaces.droid', 'task': 'pick'}, session_id='a')
    assert len(out) == 16 and {a['decoded_by'] for a in out} == {'molmobot'}
    assert molmo.calls[0][0]['encoded_by'] == 'molmobot' and not pi.calls


@pytest.mark.parametrize('descriptor', ['remote.robolab.droid', '', None, 'mujoco.franka', 'remote.molmo'])
def test_other_sessions_go_to_pi05_with_skip(router, models, descriptor):
    molmo, pi = models
    obs = {'task': 'pick'} if descriptor is None else {keys.DESCRIPTOR: descriptor}
    out = router(obs, session_id='b')
    assert [a['step'] for a in out] == list(range(4, 15))
    assert {a['decoded_by'] for a in out} == {'pi05'} and not molmo.calls


def test_route_holds_for_the_session(router, models):
    molmo, pi = models
    router({keys.DESCRIPTOR: 'remote.molmo_spaces.droid'}, session_id='a')
    router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='a')
    assert len(molmo.calls) == 2 and not pi.calls


def test_sessions_route_independently(router, models):
    molmo, pi = models
    router({keys.DESCRIPTOR: 'remote.molmo_spaces.droid'}, session_id='a')
    router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='b')
    assert [s for _, s in molmo.calls] == ['a'] and [s for _, s in pi.calls] == ['b']


def test_end_session_reaches_only_its_model_and_forgets_the_route(router, models):
    molmo, pi = models
    router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='b')
    router.end_session('b')
    router.end_session('never-started')
    assert pi.ended == ['b'] and molmo.ended == []
    router({keys.DESCRIPTOR: 'remote.molmo_spaces.droid'}, session_id='b')
    assert len(molmo.calls) == 1


def test_meta_and_close(router, models):
    meta = router.meta()
    assert meta['type'] == 'pi05' and meta['codec'] == 'pi05' and meta['router.default'] == 'pi05'
    assert meta['router.routes'] == {'molmobot': {'type': 'molmobot'}, 'pi05': {'type': 'pi05'}}
    router.close()
    assert all(m.closed for m in models)


def test_unknown_route_is_refused(models):
    molmo, _ = models
    with pytest.raises(ValueError, match='Unknown route'):
        RoutedModel([Route('molmobot', molmo, _FakeCodec('m'))], prefixes={}, default='pi05')


@pytest.fixture
def lab_router(models):
    molmo, pi = models
    return RoutedModel(
        [Route('molmobot', molmo, _FakeCodec('molmobot')), Route('pi05', pi, _FakeCodec('pi05'), skip_steps=4)],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='pi05',
        instructions={'remote.molmo_spaces.': GENERATED_INSTRUCTION},
    )


@pytest.mark.parametrize(
    'task',
    [
        'pick up the shaker.',
        'Pick up the shiny silver kettle',
        'close the brown wooden desk.',
        'open the drawer.',
        'pick up the fork and place it on the bowl.',
        'Pick up the blue patterned cat and place it next to the gold pump bottle',
        'Pick up the polished metal shuriken with four blades and place it in or on the blue bowl',
    ],
)
def test_generated_molmospaces_instructions_go_to_molmobot(lab_router, models, task):
    molmo, pi = models
    lab_router({keys.DESCRIPTOR: 'remote.molmo_spaces.droid', keys.TASK: task}, session_id='a')
    assert len(molmo.calls) == 1 and not pi.calls


@pytest.mark.parametrize(
    'task', ['Put the cube in the bowl', 'Move the mug left', 'flip the cup over', 'Pick up a fruit', '', None]
)
def test_other_molmospaces_instructions_go_to_the_default(lab_router, models, task):
    molmo, pi = models
    obs = {keys.DESCRIPTOR: 'remote.molmo_spaces.droid'} | ({} if task is None else {keys.TASK: task})
    lab_router(obs, session_id='a')
    assert len(pi.calls) == 1 and not molmo.calls


def test_instruction_patterns_leave_other_descriptors_alone(lab_router, models):
    molmo, pi = models
    lab_router({keys.DESCRIPTOR: 'remote.robolab.droid', keys.TASK: 'pick up the shaker.'}, session_id='a')
    assert len(pi.calls) == 1 and not molmo.calls
    assert lab_router.meta()['router.instructions'] == {'remote.molmo_spaces.': GENERATED_INSTRUCTION}


def test_instruction_pattern_for_an_unrouted_prefix_is_refused(models):
    molmo, _ = models
    with pytest.raises(ValueError, match='route nowhere'):
        RoutedModel(
            [Route('molmobot', molmo, _FakeCodec('m'))], prefixes={}, default='molmobot', instructions={'x.': '.*'}
        )


def test_each_route_is_its_own_inference_lane(router, models):
    molmo, pi = models
    assert router.inference_lane({keys.DESCRIPTOR: 'remote.molmo_spaces.droid'}, session_id='a') == 'molmobot'
    assert router.inference_lane({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='b') == 'pi05'
    # The first observation fixed the route: a later one with another descriptor keeps it, and no model ran.
    assert router.inference_lane({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='a') == 'molmobot'
    assert molmo.calls == [] and pi.calls == []
    router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='a')
    assert len(molmo.calls) == 1 and pi.calls == []


class _Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class _SlowModel(_FakeModel):
    def __init__(self, name, steps, clock):
        super().__init__(name, steps)
        self.clock = clock
        self.seconds = 0.0

    def __call__(self, obs, *, session_id):
        self.clock.now += self.seconds
        return super().__call__(obs, session_id=session_id)


@pytest.fixture
def adaptive(monkeypatch):
    from positronic.vendors.router import model as router_model
    from positronic.vendors.router.model import AdaptiveSkip

    clock = _Clock()
    monkeypatch.setattr(router_model.time, 'monotonic', clock)
    molmo, flux = _SlowModel('molmobot', 16, clock), _SlowModel('pi05', 32, clock)
    router = RoutedModel(
        [Route('molmobot', molmo, _FakeCodec('molmobot')), Route('pi05', flux, _FakeCodec('pi05'), skip_steps=4)],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='pi05',
        adaptive_skip=AdaptiveSkip(fps=10.0, last=2, max_sec=0.9, offset_sec=0.1, first_steps=4),
    )
    return router, clock, molmo, flux


def _call(router, clock, model, obs, session_id, seconds, queued=0.0):
    model.seconds = seconds
    router.inference_lane(obs, session_id=session_id)
    clock.now += queued
    return [a['step'] for a in router(obs, session_id=session_id)]


def test_adaptive_skip_follows_the_mean_delay_with_queue_and_offset(adaptive):
    router, clock, _, flux = adaptive
    obs = {keys.DESCRIPTOR: 'remote.robolab.droid'}
    # First call: no lead yet, the fixed first skip (not the route's own 4, which adaptive replaces; equal here).
    assert _call(router, clock, flux, obs, 's', 0.3, queued=0.2)[0] == 4
    # Delay 0.3 + 0.2 queued + 0.1 offset = 0.6 s -> 6 steps at 10 Hz.
    assert _call(router, clock, flux, obs, 's', 0.1)[0] == 6
    # Delays 0.6 and 0.2 -> mean 0.4 s -> 4 steps.
    assert _call(router, clock, flux, obs, 's', 1.5)[0] == 4
    # Delays 0.2 and 1.6 (last=2) -> mean 0.9, capped at max_sec 0.9 -> 9 steps.
    assert _call(router, clock, flux, obs, 's', 0.0)[0] == 9


def test_adaptive_skip_is_capped_by_the_last_chunk_and_keeps_min_steps(adaptive):
    router, clock, molmo, _ = adaptive
    obs = {keys.DESCRIPTOR: 'remote.molmo_spaces.droid'}
    out = _call(router, clock, molmo, obs, 'm', 5.0)
    assert out[0] == 4 and len(out) == 12
    # Mean 5.1 s, capped by max_sec 0.9 and by the last chunk (12 steps = 1.2 s) -> 9 steps; 7 remain.
    out = _call(router, clock, molmo, obs, 'm', 5.0)
    assert out[0] == 9 and len(out) == 7
    # Last chunk 7 steps = 0.7 s caps the lead -> 7 steps.
    assert _call(router, clock, molmo, obs, 'm', 0.0)[0] == 7


def test_adaptive_skip_state_is_per_session_and_cleared(adaptive):
    router, clock, _, flux = adaptive
    obs = {keys.DESCRIPTOR: 'remote.robolab.droid'}
    _call(router, clock, flux, obs, 'a', 0.7)
    assert _call(router, clock, flux, obs, 'b', 0.0)[0] == 4
    assert _call(router, clock, flux, obs, 'a', 0.0)[0] == 8
    router.end_session('a')
    assert 'a' not in router._skip_states and 'a' not in router._arrived
    assert _call(router, clock, flux, obs, 'a', 0.0)[0] == 4


def test_without_adaptive_skip_routes_keep_their_fixed_skip(router, models):
    out = router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='x')
    out2 = router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='x')
    assert out[0]['step'] == out2[0]['step'] == 4


@pytest.mark.parametrize(
    ('instruction', 'molmobot'),
    [
        ('Pick up the shiny silver kettle', True),
        ('pick up the shaker.', True),
        ('pick up the fork and place it on the bowl.', True),
        ('Pick up the red teardrop keychain holder and place it in or on the tan ceramic bowl', True),
        ('close the dresser.', True),
        ('open the drawer.', True),
        # Lab and RoboLab tasks write "put" or capitalise open/close: FLUX.
        ('Pick up the marker and put it on the right side of the table', False),
        ('Close the top drawer', False),
        ('Open the book', False),
        ('Flip over the plate', False),
        # Real-robot tasks of the 10 November check: FLUX.
        ('Put the marker in the bag', False),
        ('Move the toy to the left', False),
        ('Remove the pen from the cup and put the pen on the book', False),
        ('Use the cloth to wipe the plate', False),
    ],
)
def test_task_type_routing_ignores_the_descriptor(instruction, molmobot):
    from positronic.vendors.router.instructions import MOLMOBOT_TASK

    router = RoutedModel(
        [Route('molmobot', _FakeModel('molmobot', 16), _FakeCodec('m')), Route('flux', _FakeModel('flux', 32), _FakeCodec('f'))],
        prefixes={'': 'molmobot'},
        default='flux',
        instructions={'': MOLMOBOT_TASK},
    )
    expected = 'molmobot' if molmobot else 'flux'
    for descriptor in ('', 'remote.molmo_spaces.droid', 'remote.robolab.droid'):
        assert router.route_for(descriptor, instruction) == expected


@pytest.mark.parametrize(
    ('instruction', 'molmobot'),
    [
        # Everything `MOLMOBOT_TASK` sends to MolmoBot.
        ('Pick up the shiny silver kettle', True),
        ('pick up the shaker.', True),
        ('pick up the fork and place it on the bowl.', True),
        ('Pick up the red teardrop keychain holder and place it in or on the tan ceramic bowl', True),
        ('close the dresser.', True),
        # New: "some", and object names that hold "and" (FrankaPickDroidMiniBench, FrankaPickHardBench).
        ('Pick up some dark green wine bottle', True),
        ('Pick up some polished metal fork with curve and place it in the blue bowl', True),
        ('Pick up the framed painting of mountains and landscape', True),
        ('Pick up the slim remote control with buttons and knobs', True),
        # Lab, RoboLab and real-robot tasks stay with FLUX.
        ('Pick up the marker and put it on the right side of the table', False),
        ('Pick up the toy and put it on the plate', False),
        ('Pick up the bottle from the box and put it on the table', False),
        ('Pick a Rubik\'s cube from the storage box and put it on the table', False),
        ('Close the top drawer', False),
        ('Open the cabinet', False),
        ('Put the marker in the bag', False),
        ('Remove the pen from the cup and put the pen on the book', False),
        ('Take the banana and put it on the table', False),
    ],
)
def test_task_type_routing_v2(instruction, molmobot):
    from positronic.vendors.router.instructions import MOLMOBOT_TASK_V2

    router = RoutedModel(
        [Route('molmobot', _FakeModel('molmobot', 16), _FakeCodec('m')), Route('flux', _FakeModel('flux', 32), _FakeCodec('f'))],
        prefixes={'': 'molmobot'},
        default='flux',
        instructions={'': MOLMOBOT_TASK_V2},
    )
    expected = 'molmobot' if molmobot else 'flux'
    for descriptor in ('', 'remote.molmo_spaces.droid', 'remote.robolab.droid'):
        assert router.route_for(descriptor, instruction) == expected


class _ArrayModel(Model):
    """Answers chunks of 8-vectors (7 joints and the gripper) that the test sets before each call."""

    def __init__(self):
        self.next: list = []

    def __call__(self, obs, *, session_id):
        import numpy as np

        return [{'action': np.array(a, dtype=np.float32)} for a in self.next]

    def end_session(self, session_id):
        pass

    def meta(self):
        return {'type': 'flux'}

    def close(self):
        pass


@pytest.fixture
def fading():
    flux = _ArrayModel()
    router = RoutedModel(
        [Route('flux', flux, _FakeCodec('flux'), skip_steps=1, fade_steps=3)], prefixes={}, default='flux'
    )
    return router, flux


def _chunk(start: float, n: int, grip: float = 0.0):
    return [[start + i] * 7 + [grip] for i in range(n)]


def test_fade_joins_each_chunk_to_the_last_command(fading):
    import numpy as np

    router, flux = fading
    obs = {keys.DESCRIPTOR: ''}
    flux.next = _chunk(0.0, 6)
    first = [a['action'] for a in router(obs, session_id='s')]
    # First chunk: only the skip; nothing to join to.
    assert np.allclose([a[0] for a in first], [1, 2, 3, 4, 5])
    # Next chunk after the skip starts at 11 while the last command was 5: offset -6 fades over 3 steps (3/4, 2/4, 1/4).
    flux.next = _chunk(10.0, 7, grip=1.0)
    second = [a['action'] for a in router(obs, session_id='s')]
    assert np.allclose([a[0] for a in second], [11 - 4.5, 12 - 3.0, 13 - 1.5, 14, 15, 16])
    # Every joint is faded alike; the gripper keeps the model's value.
    assert np.allclose(second[0][:7], 6.5) and np.allclose([a[7] for a in second], 1.0)
    # The third chunk joins to the second's last command (16), not to the model's raw answer.
    flux.next = _chunk(20.0, 3)
    third = [a['action'] for a in router(obs, session_id='s')]
    assert np.allclose([a[0] for a in third], [21 - 3.75, 22 - 2.5])


def test_fade_state_is_per_session_and_cleared(fading):
    import numpy as np

    router, flux = fading
    obs = {keys.DESCRIPTOR: ''}
    flux.next = _chunk(0.0, 3)
    router(obs, session_id='a')
    flux.next = _chunk(10.0, 3)
    assert np.isclose(router(obs, session_id='b')[0]['action'][0], 11)  # b's first chunk: no fade
    assert not np.isclose(router(obs, session_id='a')[0]['action'][0], 11)  # a's second: faded
    router.end_session('a')
    assert 'a' not in router._last_actions
    assert np.isclose(router(obs, session_id='a')[0]['action'][0], 11)


def test_routes_without_fade_are_untouched(router, models):
    out = router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='x')
    out2 = router({keys.DESCRIPTOR: 'remote.robolab.droid'}, session_id='x')
    assert out[0]['step'] == out2[0]['step'] == 4 and not router._last_actions


def test_fade_also_follows_the_adaptive_skip(monkeypatch):
    import numpy as np

    from positronic.vendors.router import model as router_model
    from positronic.vendors.router.model import AdaptiveSkip

    clock = _Clock()
    monkeypatch.setattr(router_model.time, 'monotonic', clock)
    flux = _ArrayModel()
    router = RoutedModel(
        [Route('flux', flux, _FakeCodec('flux'), fade_steps=3)],
        prefixes={},
        default='flux',
        adaptive_skip=AdaptiveSkip(fps=10.0, last=2, max_sec=0.9, offset_sec=0.0, first_steps=1),
    )
    obs = {keys.DESCRIPTOR: ''}
    flux.next = _chunk(0.0, 6)
    router.inference_lane(obs, session_id='s')
    assert np.allclose([a['action'][0] for a in router(obs, session_id='s')], [1, 2, 3, 4, 5])
    # No time passed: the adaptive lead is 0 steps, so the answer starts at 10; last command 5 -> offset -5.
    flux.next = _chunk(10.0, 5)
    router.inference_lane(obs, session_id='s')
    out = [a['action'][0] for a in router(obs, session_id='s')]
    assert np.allclose(out, [10 - 3.75, 11 - 2.5, 12 - 1.25, 13, 14])


def test_grip_threshold_snaps_only_the_gripper():
    import numpy as np

    flux = _ArrayModel()
    router = RoutedModel(
        [Route('flux', flux, _FakeCodec('flux'), skip_steps=1, grip_threshold=0.5)], prefixes={}, default='flux'
    )
    flux.next = [[0.1 * i] * 7 + [g] for i, g in enumerate([0.9, 0.2, 0.49, 0.5, 0.87, 0.0])]
    out = [a['action'] for a in router({keys.DESCRIPTOR: ''}, session_id='s')]
    assert [float(a[7]) for a in out] == [0.0, 0.0, 1.0, 1.0, 0.0]
    assert np.allclose([a[0] for a in out], [0.1, 0.2, 0.3, 0.4, 0.5])
    assert all(a.dtype == np.float32 for a in out)


def test_grip_threshold_with_fade_keeps_the_faded_joints():
    import numpy as np

    flux = _ArrayModel()
    router = RoutedModel(
        [Route('flux', flux, _FakeCodec('flux'), skip_steps=1, fade_steps=3, grip_threshold=0.5)],
        prefixes={},
        default='flux',
    )
    obs = {keys.DESCRIPTOR: ''}
    flux.next = _chunk(0.0, 6, grip=0.3)
    router(obs, session_id='s')
    flux.next = _chunk(10.0, 7, grip=0.7)
    second = [a['action'] for a in router(obs, session_id='s')]
    assert np.allclose([a[0] for a in second], [11 - 4.5, 12 - 3.0, 13 - 1.5, 14, 15, 16])
    assert np.allclose([a[7] for a in second], 1.0)


def test_no_grip_threshold_leaves_the_gripper(fading):
    import numpy as np

    router, flux = fading
    flux.next = _chunk(0.0, 4, grip=0.63)
    out = [a['action'] for a in router({keys.DESCRIPTOR: ''}, session_id='s')]
    assert np.allclose([a[7] for a in out], 0.63)


def test_grip_empty_drops_hysteresis_only_while_the_gripper_is_closed_on_nothing():
    flux = _ArrayModel()
    router = RoutedModel(
        [
            Route(
                'flux',
                flux,
                _FakeCodec('flux'),
                grip_threshold=0.5,
                grip_open_below=0.15,
                grip_empty_at=0.88,
                grip_state_key='grip_pos',
            )
        ],
        prefixes={},
        default='flux',
    )
    flux.next = [[0.0] * 7 + [g] for g in [0.6, 0.4]]
    # Fingers stopped on an object (0.73): the hysteresis holds, 0.4 stays closed.
    got = router({keys.DESCRIPTOR: '', 'grip_pos': [0.73]}, session_id='s')
    assert [float(a['action'][7]) for a in got] == [1.0, 1.0]
    # Fingers fully closed (0.9): nothing in hand, so 0.4 reopens.
    got = router({keys.DESCRIPTOR: '', 'grip_pos': [0.9]}, session_id='s')
    assert [float(a['action'][7]) for a in got] == [1.0, 0.0]
    # No position in the request: the hysteresis holds as before.
    flux.next = [[0.0] * 7 + [g] for g in [0.6, 0.4]]
    assert [float(a['action'][7]) for a in router({keys.DESCRIPTOR: ''}, session_id='t')] == [1.0, 1.0]


def test_grip_hysteresis_holds_state_between_thresholds_across_chunks():
    flux = _ArrayModel()
    router = RoutedModel(
        [Route('flux', flux, _FakeCodec('flux'), grip_threshold=0.5, grip_open_below=0.3)],
        prefixes={},
        default='flux',
    )
    obs = {keys.DESCRIPTOR: ''}
    flux.next = [[0.0] * 7 + [g] for g in [0.4, 0.6, 0.45, 0.31]]
    assert [float(a['action'][7]) for a in router(obs, session_id='s')] == [0.0, 1.0, 1.0, 1.0]
    # The next chunk starts between the thresholds: still closed until it reaches 0.3.
    flux.next = [[0.0] * 7 + [g] for g in [0.4, 0.29, 0.45, 0.5]]
    assert [float(a['action'][7]) for a in router(obs, session_id='s')] == [1.0, 0.0, 0.0, 1.0]
    # A new session starts open; ending one clears its state.
    flux.next = [[0.0] * 7 + [0.4]]
    assert float(router(obs, session_id='t')[0]['action'][7]) == 0.0
    router.end_session('s')
    assert 's' not in router._grip_closed
