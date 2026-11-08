import logging
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torchvision

from positronic.offboard.spec import Model
from positronic.policy import keys as policy_keys
from positronic.policy.base import Obs
from positronic.policy.codecs import ACTION
from positronic.vendors import molmobot

logger = logging.getLogger(__name__)

# MolmoBot-DROID takes the left shoulder view and the wrist view, as MolmoSpaces renders them.
_IMAGE_SIZE = (368, 640)
STATE_DIM = 8  # [joint_positions(7), gripper finger qpos(1)]
_ARM_DOF = 7
# The checkpoint predicts the Robotiq actuator command in [0, 255]; the upstream eval closes above the midpoint.
_GRIPPER_CLOSE_THRESHOLD = 128.0
# The upstream eval scales each step's joint motion down to at most this many radians on any joint.
DEFAULT_MAX_JOINT_DELTA = 0.2
SHOULDER_SIDE_HEAD = Path(__file__).with_name('shoulder_side.npz')


def scaled_noise_generate_actions(model: Any, noise_scale: float):
    """``model.generate_actions`` with the initial flow-matching noise multiplied by ``noise_scale``."""

    # HACK: a copy of `MolmoBot.generate_actions` at MolmoBot 33c0ca7, which takes no noise scale. Only the
    # `noise_scale *` factor differs. Keep it in step with the MolmoBot revision that the image installs.
    @torch.no_grad()
    def generate_actions(
        input_ids,
        input_embeddings=None,
        attention_mask=None,
        attention_bias=None,
        response_mask=None,
        subsegment_ids=None,
        position_ids=None,
        labels=None,
        loss_masks=None,
        images=None,
        image_masks=None,
        token_pooling=None,
        low_res_token_pooling=None,
        response_logits_only=False,
        past_key_values=None,
        use_cache=False,
        last_logits_only=False,
        append_last_valid_logits=None,
        states=None,
        num_steps=None,
        generator=None,
    ):
        if states is None:
            raise ValueError('States must be provided for action generation')
        encoder_attention_mask = model._get_encoder_attention_mask(input_ids, attention_mask)
        _, layer_states = model._run_backbone(
            collect_layer_hidden_states=True,
            output_hidden_states=False,
            input_ids=input_ids,
            input_embeddings=input_embeddings,
            attention_mask=attention_mask,
            attention_bias=attention_bias,
            response_mask=response_mask,
            subsegment_ids=subsegment_ids,
            position_ids=position_ids,
            labels=labels,
            loss_masks=loss_masks,
            images=images,
            image_masks=image_masks,
            token_pooling=token_pooling,
            low_res_token_pooling=low_res_token_pooling,
            response_logits_only=response_logits_only,
            past_key_values=past_key_values,
            use_cache=use_cache,
            last_logits_only=last_logits_only,
            append_last_valid_logits=append_last_valid_logits,
        )
        if layer_states is None:
            raise RuntimeError('Failed to capture hidden states for action generation.')
        layer_states = model._select_layer_states(layer_states)
        states = model.adapt_state_based_on_mode(states)

        steps = num_steps or model.config.flow_matching_num_steps
        batch_size = layer_states[0].shape[0]
        device = layer_states[0].device
        trajectory = noise_scale * torch.randn(
            (batch_size, model.config.action_horizon, model.config.action_dim), device=device, generator=generator
        )
        dt = 1.0 / steps
        for i in range(steps):
            t = torch.full((batch_size,), i / steps, device=device)
            velocity = model.action_expert(
                trajectory,
                t,
                layer_states,
                encoder_attention_mask=encoder_attention_mask,
                state_embeddings=states,
                states_mode=model.config.states_mode,
            )
            trajectory = trajectory + dt * velocity
        return trajectory

    return generate_actions


def warm_observation() -> dict[str, Any]:
    """Zero-filled inputs one inference can run on, so the model's first-call cost is paid before it serves."""
    return {
        molmobot.SHOULDERS: [np.zeros((*_IMAGE_SIZE, 3), dtype=np.uint8) for _ in range(2)],
        molmobot.WRIST: np.zeros((*_IMAGE_SIZE, 3), dtype=np.uint8),
        molmobot.STATE: np.zeros(STATE_DIM, dtype=np.float32),
        molmobot.TASK: '',
    }


def limit_joint_steps(joints: np.ndarray, start: np.ndarray, max_delta: float) -> np.ndarray:
    """``joints`` with each step's motion from the step before, ``start`` first, scaled down to ``max_delta``."""
    out = np.empty_like(joints)
    previous = start
    for t, target in enumerate(joints):
        delta = target - previous
        scale = np.max(np.abs(delta)) / max_delta
        previous = previous + delta / scale if scale > 1 else target
        out[t] = previous
    return out


class ShoulderSide:
    """Scores how much a view looks like the left shoulder camera rather than the right one.

    The right shoulder camera is the left one's pose mirrored across the robot, so its view looks like a left view
    flipped left to right: the robot base sits at the other bottom corner. A linear head on a 3x5 grid of ImageNet
    ResNet-18 features tells the two apart; ``shoulder_side_fit.py`` fits it on MolmoBot-Data left shoulder frames
    and their mirror images. A higher score is more left.
    """

    INPUT_SIZE = (176, 312)
    _MEAN = (0.485, 0.456, 0.406)
    _STD = (0.229, 0.224, 0.225)

    def __init__(self, backbone_path: str | None, head_path: Path | None = SHOULDER_SIDE_HEAD, device: str = 'cpu'):
        net = torchvision.models.resnet18()
        if backbone_path is not None:
            net.load_state_dict(torch.load(backbone_path, map_location='cpu', weights_only=True))
        grid = torch.nn.Sequential(torch.nn.AdaptiveAvgPool2d((3, 5)), torch.nn.Flatten())
        self._net = torch.nn.Sequential(*list(net.children())[:-2], grid).eval().to(device)
        self._device = device
        self._mean = torch.tensor(self._MEAN, device=device).view(1, 3, 1, 1)
        self._std = torch.tensor(self._STD, device=device).view(1, 3, 1, 1)
        self._coef = self._intercept = None
        if head_path is not None:
            head = np.load(head_path)
            self._coef = head['coef'].astype(np.float32).reshape(-1)
            self._intercept = float(head['intercept'])

    @torch.inference_mode()
    def features(self, views: list[np.ndarray]) -> np.ndarray:
        x = torch.from_numpy(np.stack([np.ascontiguousarray(v) for v in views])).to(self._device)
        x = x.permute(0, 3, 1, 2).float() / 255
        x = torch.nn.functional.interpolate(x, size=self.INPUT_SIZE, mode='bilinear', antialias=True)
        return self._net((x - self._mean) / self._std).cpu().numpy()

    def scores(self, views: list[np.ndarray]) -> np.ndarray:
        return self.features(views) @ self._coef + self._intercept


class MolmoBotModel(Model):
    """MolmoBot-DROID through its upstream ``SynthManipMolmoInferenceWrapper``.

    The checkpoint reads two frames of each view, the current one and the one ``obs_step_delta`` steps before. A
    client that executes ``obs_step_delta / frame_lag`` steps of each chunk took those frames ``frame_lag`` calls
    before. The first call of a session sends the current frames alone, as the upstream eval does; until
    ``frame_lag`` calls have passed, the oldest frames the session has stand in.

    The eval charges inference time to the episode, so a client may request a chunk ``skip_steps`` steps before the
    one in play ends. The answer then starts that many steps after its observation, and the model drops them.

    With two candidate shoulder views, the first call of a session serves the one ``shoulder_side`` scores more left,
    and the session keeps it.

    ``action_expert`` is a state dict of a fine-tune that trained part of the checkpoint; it replaces those weights.
    ``noise_scale`` multiplies the noise that flow matching starts from: 0 always gives the same chunk.
    """

    def __init__(
        self,
        checkpoint_dir: str,
        *,
        num_flow_steps: int | None = None,
        max_joint_delta: float,
        shoulder_side: ShoulderSide | None,
        frame_lag: int = 1,
        skip_steps: int = 0,
        action_expert: str | None = None,
        noise_scale: float = 1.0,
    ):
        # The wrapper falls back to the CPU without CUDA, and a 5B model there serves too slowly to act.
        if not torch.cuda.is_available():
            raise RuntimeError('MolmoBot found no CUDA GPU.')
        # The upstream `olmo` package is no positronic dependency: the image puts it on PYTHONPATH.
        from olmo.models.molmobot.inference_wrapper import SynthManipMolmoInferenceWrapper  # noqa: PLC0415

        self._agent = SynthManipMolmoInferenceWrapper(
            checkpoint_path=checkpoint_dir, num_flow_steps=num_flow_steps, states_mode='cross_attn'
        )
        checkpoint_id = checkpoint_dir.rstrip('/').split('/')[-1]
        if action_expert is not None:
            weights = torch.load(action_expert, map_location='cpu', weights_only=True)
            unexpected = self._agent.model.load_state_dict(weights, strict=False).unexpected_keys
            if unexpected:
                raise ValueError(f'{action_expert} holds weights the checkpoint does not have: {unexpected[:5]}')
            logger.info(f'Loaded {len(weights)} fine-tuned tensors from {action_expert}')
            checkpoint_id = f'{checkpoint_id}+{Path(action_expert).name}'
        if noise_scale != 1.0:
            model = self._agent.model
            model.generate_actions = scaled_noise_generate_actions(model, noise_scale)
            logger.info(f'The initial flow noise is scaled by {noise_scale}')
        self._max_joint_delta = max_joint_delta
        self._shoulder_side = shoulder_side
        self._shoulder: dict[str, int] = {}
        self._frame_lag = frame_lag
        self._skip_steps = skip_steps
        # Per session: the number of calls and their total and longest seconds, which `end_session` logs.
        self._latency: dict[str, list[float]] = {}
        self._previous_frames: dict[str, deque[list[np.ndarray]]] = {}
        self._meta = {
            policy_keys.TYPE: 'molmobot',
            'checkpoint_dir': checkpoint_dir,
            policy_keys.CHECKPOINT_ID: checkpoint_id,
        }

    def _left_shoulder(self, shoulders: list[np.ndarray], session_id: str) -> int:
        if session_id not in self._shoulder:
            if len(shoulders) == 1 or self._shoulder_side is None:
                self._shoulder[session_id] = 0
            else:
                scores = self._shoulder_side.scores(shoulders)
                left = self._shoulder[session_id] = int(np.argmax(scores))
                logger.info(f'Session {session_id}: left shoulder is view {left}, scores {scores}')
        return self._shoulder[session_id]

    def __call__(self, obs: Obs, *, session_id: str) -> list[dict[str, Any]]:
        shoulders = list(obs[molmobot.SHOULDERS])
        frames = [shoulders[self._left_shoulder(shoulders, session_id)], obs[molmobot.WRIST]]
        history = self._previous_frames.setdefault(session_id, deque(maxlen=self._frame_lag))
        # Upstream order: per view, oldest frame first.
        images = [f for pair in zip(history[0], frames, strict=True) for f in pair] if history else frames
        state = np.asarray(obs[molmobot.STATE], dtype=np.float32)
        start = time.monotonic()
        chunk = self._agent.get_action_chunk(images=images, task_description=obs.get(molmobot.TASK, ''), state=state)
        elapsed = time.monotonic() - start
        latency = self._latency.setdefault(session_id, [0, 0.0, 0.0])
        latency[0] += 1
        latency[1] += elapsed
        latency[2] = max(latency[2], elapsed)
        history.append(frames)

        joints = limit_joint_steps(chunk[:, :_ARM_DOF].astype(np.float64), state[:_ARM_DOF], self._max_joint_delta)
        grip = (chunk[:, _ARM_DOF] > _GRIPPER_CLOSE_THRESHOLD).astype(np.float64)
        actions = [{ACTION: np.append(j, g)} for j, g in zip(joints, grip, strict=True)]
        return actions[self._skip_steps :]

    def end_session(self, session_id: str) -> None:
        self._previous_frames.pop(session_id, None)
        self._shoulder.pop(session_id, None)
        if latency := self._latency.pop(session_id, None):
            calls, total, longest = latency
            logger.info(
                f'Session {session_id}: {calls} calls, inference mean {1000 * total / calls:.0f} ms, '
                f'max {1000 * longest:.0f} ms'
            )

    def meta(self) -> dict[str, Any]:
        return self._meta

    def close(self):
        if self._agent is not None:
            del self._agent
            self._agent = None
            self._previous_frames.clear()
            self._shoulder.clear()
            self._latency.clear()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
