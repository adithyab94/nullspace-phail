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


def test_a_route_yields_as_configured(models):
    molmo, pi = models
    router = RoutedModel(
        [Route('molmobot', molmo, _FakeCodec('molmobot')), Route('pi05', pi, _FakeCodec('pi05'))],
        prefixes={'remote.molmo_spaces.': 'molmobot'},
        default='pi05',
        yields={'pi05': ('molmobot', 0.3)},
    )
    assert router.inference_yield('pi05') == ('molmobot', 0.3)
    assert router.inference_yield('molmobot') is None
    assert router.meta()['router.yields'] == {'pi05': ['molmobot', 0.3]}


@pytest.mark.parametrize('yields', [{'pi05': ('nobody', 0.3)}, {'nobody': ('pi05', 0.3)}, {'pi05': ('pi05', 0.3)}])
def test_a_yield_between_unknown_or_equal_routes_is_refused(models, yields):
    molmo, pi = models
    with pytest.raises(ValueError, match='yield'):
        RoutedModel(
            [Route('molmobot', molmo, _FakeCodec('molmobot')), Route('pi05', pi, _FakeCodec('pi05'))],
            prefixes={'remote.molmo_spaces.': 'molmobot'},
            default='pi05',
            yields=yields,
        )
