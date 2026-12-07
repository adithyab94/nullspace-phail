import logging
import re
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from statistics import fmean
from typing import Any

import numpy as np

from positronic import keys
from positronic.offboard.spec import Model
from positronic.policy.base import Obs
from positronic.policy.codecs import ACTION, Codec

logger = logging.getLogger(__name__)


@dataclass
class Route:
    """A model, the server codec that speaks to it, and the steps of each chunk it drops.

    ``skip_steps`` drops the steps of each answer that the client's ``inference_lead`` plays the old chunk over. A
    model that drops them itself, as MolmoBot does, takes 0 here.

    ``fade_steps`` > 0 joins each answer after a session's first to the last command of the answer before: the offset
    of the first ``fade_joints`` entries of ``ACTION`` between that command and the new answer's first step fades out
    linearly over ``fade_steps`` steps, so the arm is not told to jump at the chunk boundary. Other entries (the
    gripper) stay as the model says.

    ``grip_threshold`` set snaps the gripper entry (``ACTION[grip_index]``, the closed fraction) to 1.0 at or above it
    and to 0.0 below, so a closing gripper squeezes fully instead of stopping at a half-closed target. With
    ``grip_open_below`` too, the snap has hysteresis: it closes at or above ``grip_threshold``, opens at or below
    ``grip_open_below``, and between the two keeps the session's last snapped state (open before the first).

    ``grip_empty_at`` set, with ``grip_state_key`` naming the gripper position in the encoded request: when the
    observed gripper is closed at least that far, it has closed on nothing, so the hysteresis is dropped for that
    answer and the plain ``grip_threshold`` snap lets the model reopen and try again. While an object is held the
    fingers stop short of it and the hysteresis holds.
    """

    name: str
    model: Model
    codec: Codec
    skip_steps: int = 0
    fade_steps: int = 0
    fade_joints: int = 7
    grip_threshold: float | None = None
    grip_open_below: float | None = None
    grip_index: int = 7
    grip_empty_at: float | None = None
    grip_state_key: str | None = None


@dataclass(frozen=True)
class AdaptiveSkip:
    """Drops from each answer the steps that the client's adaptive lead plays the old chunk over.

    The client stack's ``DelayEstimate.mean(last, max_sec)`` requests each chunk as long before the old one ends as the
    mean of its last ``last`` call delays (capped at ``max_sec``, and at the old chunk's length). The new chunk then
    starts that lead after its observation, so its first ``round(lead * fps)`` steps are already past. The server
    mirrors the client's estimate with its own delays: from a request's arrival (``inference_lane``) to the answer,
    plus ``offset_sec`` for what the client sees beyond that (encoding, transfer, reading the answer). A session's
    first call has no lead and drops ``first_steps``. At least ``min_keep`` steps always remain.
    """

    fps: float
    last: int
    max_sec: float
    offset_sec: float
    first_steps: int
    min_keep: int = 4

    def __post_init__(self):
        if self.fps <= 0 or self.last < 1 or self.max_sec < 0 or self.first_steps < 0 or self.min_keep < 1:
            raise ValueError(f'Invalid adaptive skip: {self}')


class _SkipState:
    """One session's call delays and the length of its last chunk, as the client sees them."""

    def __init__(self, last: int):
        self.delays: deque[float] = deque(maxlen=last)
        self.last_len: int | None = None


class RoutedModel(Model):
    """Serves each session with one of several models, chosen by the descriptor of its first observation.

    ``prefixes`` maps a descriptor prefix to the route it selects; the first match wins. ``instructions`` can narrow a
    prefix: it maps the prefix to a regular expression that the session's instruction must match in full, or the
    prefix selects nothing. A session that no prefix selects, or that carries no descriptor, goes to ``default``. The
    choice holds for the whole session.

    The server must have no codec of its own: each route encodes the raw observation with its own codec.

    Each route is its own inference lane: a call to one route never waits for a call to another, while calls to one
    route still run one at a time. On one container, a long FLUX call no longer holds up MolmoBot's sessions.

    With ``adaptive_skip``, every route's answers drop the steps that the client's adaptive lead covers, in place of
    each route's fixed ``skip_steps``; the routes' models must not drop steps themselves.
    """

    def __init__(
        self,
        routes: Sequence[Route],
        prefixes: dict[str, str],
        default: str,
        instructions: dict[str, str] | None = None,
        adaptive_skip: AdaptiveSkip | None = None,
    ):
        self._routes = {r.name: r for r in routes}
        if len(self._routes) != len(routes):
            raise ValueError(f'Route names must be unique: {[r.name for r in routes]}')
        for name in (*prefixes.values(), default):
            if name not in self._routes:
                raise ValueError(f'Unknown route {name!r}; routes are {sorted(self._routes)}')
        self._prefixes = dict(prefixes)
        unknown = set(instructions or {}) - set(self._prefixes)
        if unknown:
            raise ValueError(f'Instruction patterns for prefixes that route nowhere: {sorted(unknown)}')
        self._instructions = {prefix: re.compile(pattern) for prefix, pattern in (instructions or {}).items()}
        self._default = default
        self._sessions: dict[str, tuple[Route, Callable[[Obs], Any]]] = {}
        self._adaptive_skip = adaptive_skip
        self._skip_states: dict[str, _SkipState] = {}
        self._arrived: dict[str, float] = {}
        self._last_actions: dict[str, np.ndarray] = {}
        self._grip_closed: dict[str, bool] = {}

    def route_for(self, descriptor: str, instruction: str = '') -> str:
        for prefix, name in self._prefixes.items():
            if not descriptor.startswith(prefix):
                continue
            pattern = self._instructions.get(prefix)
            if pattern is None or pattern.fullmatch(instruction):
                return name
        return self._default

    def _session(self, obs: Obs, session_id: str) -> tuple[Route, Callable[[Obs], Any]]:
        if session_id not in self._sessions:
            first = dict(obs)
            descriptor = str(first.get(keys.DESCRIPTOR) or '')
            instruction = str(first.get(keys.TASK) or '')
            route = self._routes[self.route_for(descriptor, instruction)]
            call = partial(self._call_route, route, session_id)
            if self._adaptive_skip is not None:
                self._skip_states[session_id] = _SkipState(self._adaptive_skip.last)
            self._sessions[session_id] = (route, route.codec.wrap(call))
            logger.info(f'Session {session_id}: descriptor {descriptor!r}, route {route.name}, task {instruction!r}')
        return self._sessions[session_id]

    def inference_lane(self, obs: Obs, *, session_id: str) -> str:
        """The name of the session's route; the first observation chooses it, as ``__call__`` would.

        The server asks before the call waits for its lane, so this is when the request arrived.
        """
        self._arrived[session_id] = time.monotonic()
        return self._session(obs, session_id)[0].name

    def _adaptive_steps(self, state: _SkipState, chunk_len: int) -> int:
        skip = self._adaptive_skip
        assert skip is not None
        if not state.delays or state.last_len is None:
            steps = skip.first_steps
        else:
            lead_sec = min(fmean(state.delays), skip.max_sec, state.last_len / skip.fps)
            steps = round(lead_sec * skip.fps)
        return max(0, min(steps, chunk_len - skip.min_keep))

    def _call_route(self, route: Route, session_id: str, encoded: dict) -> Any:
        state = self._skip_states.get(session_id)
        if state is None:
            result = route.model(encoded, session_id=session_id)
            if route.skip_steps:
                result = result[route.skip_steps :]
            return self._post(route, session_id, result, encoded)
        arrived = self._arrived.pop(session_id, None) or time.monotonic()
        result = route.model(encoded, session_id=session_id)
        steps = self._adaptive_steps(state, len(result))
        if steps:
            result = result[steps:]
        result = self._post(route, session_id, result, encoded)
        assert self._adaptive_skip is not None
        state.delays.append(time.monotonic() - arrived + self._adaptive_skip.offset_sec)
        state.last_len = len(result)
        return result

    def _post(self, route: Route, session_id: str, result: list[dict], encoded: Any = None) -> list[dict]:
        if route.fade_steps:
            result = self._fade(route, session_id, result)
        if route.grip_threshold is not None:
            result = self._snap_grip(route, session_id, result, self._empty_grip(route, encoded))
        return result

    @staticmethod
    def _empty_grip(route: Route, encoded: Any) -> bool:
        if route.grip_empty_at is None or route.grip_state_key is None or not isinstance(encoded, dict):
            return False
        position = encoded.get(route.grip_state_key)
        if position is None:
            return False
        return float(np.ravel(np.asarray(position, dtype=np.float64))[0]) >= route.grip_empty_at

    def _snap_grip(self, route: Route, session_id: str, result: list[dict], empty: bool = False) -> list[dict]:
        close_at = route.grip_threshold
        open_at = None if empty else route.grip_open_below
        closed = self._grip_closed.get(session_id, False)
        snapped = []
        for step in result:
            action = np.array(step[ACTION], copy=True)
            grip = float(action[route.grip_index])
            if open_at is None:
                closed = grip >= close_at
            elif grip >= close_at:
                closed = True
            elif grip <= open_at:
                closed = False
            action[route.grip_index] = 1.0 if closed else 0.0
            snapped.append({**step, ACTION: action})
        self._grip_closed[session_id] = closed
        return snapped

    def _fade(self, route: Route, session_id: str, result: list[dict]) -> list[dict]:
        if not result:
            return result
        joints, steps = route.fade_joints, route.fade_steps
        previous = self._last_actions.get(session_id)
        if previous is not None:
            offset = previous[:joints] - np.asarray(result[0][ACTION], dtype=np.float64)[:joints]
            faded = []
            for i, step in enumerate(result):
                if i < steps:
                    action = np.array(step[ACTION], copy=True)
                    action[:joints] = action[:joints] + offset * ((steps - i) / (steps + 1))
                    step = {**step, ACTION: action}
                faded.append(step)
            result = faded
        self._last_actions[session_id] = np.array(result[-1][ACTION], dtype=np.float64, copy=True)
        return result

    def __call__(self, obs: Obs, *, session_id: str) -> Any:
        _, call = self._session(obs, session_id)
        return call(obs)

    def end_session(self, session_id: str) -> None:
        entry = self._sessions.pop(session_id, None)
        self._skip_states.pop(session_id, None)
        self._arrived.pop(session_id, None)
        self._last_actions.pop(session_id, None)
        self._grip_closed.pop(session_id, None)
        if entry is not None:
            entry[0].model.end_session(session_id)

    def meta(self) -> dict[str, Any]:
        """The default route's model and codec meta, which a session states before its first observation."""
        default = self._routes[self._default]
        return {
            **default.model.meta(),
            **default.codec.meta,
            'router.routes': {name: r.model.meta() for name, r in self._routes.items()},
            'router.prefixes': dict(self._prefixes),
            'router.instructions': {prefix: p.pattern for prefix, p in self._instructions.items()},
            'router.default': self._default,
        }

    def close(self) -> None:
        for route in self._routes.values():
            route.model.close()
