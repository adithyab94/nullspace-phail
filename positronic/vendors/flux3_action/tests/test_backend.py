"""`backend.py` runs in BFL's environment; here BFL's modules and torch are stand-ins, and the server is real."""

import asyncio
import contextlib
import importlib
import json
import socket
import sys
import threading
import time
import types

import pytest
import websockets

NEW_CAPTION_S = 1.5
CALL_S = 0.1


class _Policy:
    device = 'cuda'

    def __init__(self, grad):
        self._grad = grad
        self.cache: set[str] = set()

    def _context(self, caption, device):
        assert self._grad.off, 'the caption was encoded outside no_grad'
        if caption not in self.cache:
            time.sleep(NEW_CAPTION_S if caption.startswith('new') else 0)
            self.cache.add(caption)


class _Adapter:
    def __init__(self, policy):
        self.policy = policy
        self.threads: set[str] = set()

    def infer(self, obs):
        assert obs['prompt'] in self.policy.cache, 'the call came before its context'
        self.threads.add(threading.current_thread().name)
        time.sleep(CALL_S)
        return {'action': [[0.0]]}


@pytest.fixture
def backend(monkeypatch):
    grad = threading.local()
    grad.off = False

    @contextlib.contextmanager
    def no_grad():
        grad.off = True
        try:
            yield
        finally:
            grad.off = False

    protocol = types.SimpleNamespace(Packer=lambda: types.SimpleNamespace(pack=json.dumps), unpackb=json.loads)
    robolab = types.SimpleNamespace(INTERNAL_ERROR=1011, RoboLabPolicy=object)
    serving = types.SimpleNamespace(protocol=protocol, robolab=robolab)
    for name, module in {
        'torch': types.SimpleNamespace(no_grad=no_grad),
        'flux_action': types.SimpleNamespace(serving=serving),
        'flux_action.serving': serving,
        'flux_action.serving.protocol': protocol,
        'flux_action.serving.robolab': robolab,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, 'positronic.vendors.flux3_action.backend', raising=False)
    return importlib.import_module('positronic.vendors.flux3_action.backend'), grad


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def test_a_new_caption_holds_up_no_other_session(backend):
    module, grad = backend
    adapter = _Adapter(_Policy(grad))
    port = _free_port()
    server = threading.Thread(
        name='server-loop',
        target=module.serve_concurrent,
        args=(adapter,),
        kwargs={'host': '127.0.0.1', 'port': port, 'metadata': {'m': 1}},
        daemon=True,
    )
    server.start()

    async def session(prompt, calls):
        for _ in range(50):
            try:
                ws = await websockets.connect(f'ws://127.0.0.1:{port}')
                break
            except OSError:
                await asyncio.sleep(0.05)
        async with ws:
            assert json.loads(await ws.recv()) == {'m': 1}
            times = []
            for _ in range(calls):
                started = time.monotonic()
                await ws.send(json.dumps({'prompt': prompt}))
                assert 'action' in json.loads(await ws.recv())
                times.append(time.monotonic() - started)
            return times

    async def run():
        await session('known', 1)
        return await asyncio.gather(session('new caption', 2), session('known', 8))

    new, known = asyncio.run(run())
    assert new[0] >= NEW_CAPTION_S and new[1] < NEW_CAPTION_S
    # Without the encoder's thread, a call of the other session would wait out the new caption's encoding.
    assert max(known) < NEW_CAPTION_S / 2
    # The policy runs where BFL's server runs it, on the event loop's thread.
    assert adapter.threads == {'server-loop'}
