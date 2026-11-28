import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from positronic import keys
from positronic.offboard.spec import Model
from positronic.policy.base import Obs
from positronic.policy.codecs import Codec

logger = logging.getLogger(__name__)


@dataclass
class Route:
    """A model, the server codec that speaks to it, and the steps of each chunk it drops.

    ``skip_steps`` drops the steps of each answer that the client's ``inference_lead`` plays the old chunk over. A
    model that drops them itself, as MolmoBot does, takes 0 here.
    """

    name: str
    model: Model
    codec: Codec
    skip_steps: int = 0


class RoutedModel(Model):
    """Serves each session with one of several models, chosen by the descriptor of its first observation.

    ``prefixes`` maps a descriptor prefix to the route it selects; the first match wins. ``instructions`` can narrow a
    prefix: it maps the prefix to a regular expression that the session's instruction must match in full, or the
    prefix selects nothing. A session that no prefix selects, or that carries no descriptor, goes to ``default``. The
    choice holds for the whole session.

    The server must have no codec of its own: each route encodes the raw observation with its own codec.

    Each route is its own inference lane: a call to one route never waits for a call to another, while calls to one
    route still run one at a time. On one container, a long FLUX call no longer holds up MolmoBot's sessions.
    ``yields`` maps a route to another route and a time: its calls wait that long at most for the other's running
    call to end, so the two share the GPU less. A container that serves one route never waits.
    """

    def __init__(
        self,
        routes: Sequence[Route],
        prefixes: dict[str, str],
        default: str,
        instructions: dict[str, str] | None = None,
        yields: dict[str, tuple[str, float]] | None = None,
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
        self._yields = {lane: (other, float(wait)) for lane, (other, wait) in (yields or {}).items()}
        for lane, (other, _) in self._yields.items():
            if lane not in self._routes or other not in self._routes or lane == other:
                raise ValueError(f'A yield names routes {lane!r} -> {other!r}; routes are {sorted(self._routes)}')
        self._default = default
        self._sessions: dict[str, tuple[Route, Callable[[Obs], Any]]] = {}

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
            self._sessions[session_id] = (route, route.codec.wrap(call))
            logger.info(f'Session {session_id}: descriptor {descriptor!r}, route {route.name}, task {instruction!r}')
        return self._sessions[session_id]

    def inference_lane(self, obs: Obs, *, session_id: str) -> str:
        """The name of the session's route; the first observation chooses it, as ``__call__`` would."""
        return self._session(obs, session_id)[0].name

    def inference_yield(self, lane: str) -> tuple[str, float] | None:
        """The route that a call to route ``lane`` gives way to, and for how long, as ``yields`` says."""
        return self._yields.get(lane)

    @staticmethod
    def _call_route(route: Route, session_id: str, encoded: dict) -> Any:
        result = route.model(encoded, session_id=session_id)
        if route.skip_steps:
            result = result[route.skip_steps :]
        return result

    def __call__(self, obs: Obs, *, session_id: str) -> Any:
        _, call = self._session(obs, session_id)
        return call(obs)

    def end_session(self, session_id: str) -> None:
        entry = self._sessions.pop(session_id, None)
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
            'router.yields': {lane: list(rule) for lane, rule in self._yields.items()},
        }

    def close(self) -> None:
        for route in self._routes.values():
            route.model.close()
