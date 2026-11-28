"""The model an inference server loads, and the policy deployment it serves the model through."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from positronic.drivers.roboarm import keys as roboarm_keys
from positronic.policy.base import Obs, Policy
from positronic.policy.codecs import Codec


class Model(ABC):
    """A loaded inference callable and the resources it owns."""

    @abstractmethod
    def __call__(self, obs: Obs, *, session_id: str) -> Any: ...

    def end_session(self, session_id: str) -> None:
        """Release one session's state after its calls finish; keep the loaded model available."""
        return None

    def inference_lane(self, obs: Obs, *, session_id: str) -> str:
        """The lane of the call that ``obs`` starts: the server runs one call per lane at a time.

        Calls in different lanes run at once, so a model that serves sessions from independent backends can name a
        lane per backend. The server asks on its event loop, before the call, so the answer must be quick. One lane
        for every call, the default, serves one call at a time.
        """
        return ''

    def inference_yield(self, lane: str) -> tuple[str, float] | None:
        """The lane that a call in ``lane`` gives way to, and the most seconds it waits; ``None`` waits for none.

        Once it holds its own lane, such a call waits until the other lane has no call running, or until the time
        runs out, and then runs. Lanes that share one GPU can so keep a quick model's calls off a slow model's.
        """
        return None

    def meta(self) -> dict[str, Any]:
        return {}

    def close(self) -> None:
        """Release the model's resources after all calls have finished."""
        return None


@dataclass
class PolicyDeployment:
    """A client stack of processors and codecs, and an optional server codec, which a session may retune."""

    local: Policy
    codec: Codec | None = None
    compress_images: bool = True

    def __post_init__(self) -> None:
        if self.codec is None:
            return
        both = (
            self.codec.meta.get(roboarm_keys.EE_FRAMES, {}).keys()
            & self.local.meta().get(roboarm_keys.EE_FRAMES, {}).keys()
        )
        if both:
            raise ValueError(
                f'Only one side of a deployment may declare the {roboarm_keys.EE_FRAMES} of {sorted(both)}'
            )

    def meta(self) -> dict[str, Any]:
        """The server codec's meta and the client stack's, with the frames each side states merged per signal."""
        codec_meta = self.codec.meta if self.codec is not None else {}
        local_meta = self.local.meta()
        frames = {**codec_meta.get(roboarm_keys.EE_FRAMES, {}), **local_meta.get(roboarm_keys.EE_FRAMES, {})}
        meta = {**codec_meta, **local_meta}
        if frames:
            meta[roboarm_keys.EE_FRAMES] = frames
        return meta
