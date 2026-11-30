"""Serve FLUX 3 Action's DROID policy with Black Forest Labs' own server, for `server.py` on this machine.

It runs in BFL's own environment, so it imports nothing from positronic.

Usage
  python -P backend.py --checkpoint black-forest-labs/flux-3-action-droid --revision <commit> \
      --subfolder variants/gd [--port 9000]
"""

import argparse
import asyncio
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import torch
import websockets
import websockets.asyncio.server
from flux_action.serving import protocol, robolab


async def _handle(websocket, adapter: robolab.RoboLabPolicy, metadata: dict[str, Any], prepare) -> None:
    """BFL's `robolab._handle`, with each new caption encoded off the event loop.

    BFL's handler runs each call on the event loop, so a session's call holds up every other session's. With the text
    encoder on the CPU, a new caption takes about 2 s. Here a new caption is encoded on its own thread first, while the
    event loop keeps serving the other sessions; the call then finds its context in the policy's cache.
    """
    packer = protocol.Packer()
    await websocket.send(packer.pack(metadata))
    prev_total = None
    while True:
        try:
            started = time.monotonic()
            obs = protocol.unpackb(await websocket.recv())
            infer_started = time.monotonic()
            await prepare(str(obs.get('prompt', '') or ''))
            response = adapter.infer(obs)
            response['server_timing'] = {'infer_ms': (time.monotonic() - infer_started) * 1000}
            if prev_total is not None:
                response['server_timing']['prev_total_ms'] = prev_total * 1000
            await websocket.send(packer.pack(response))
            prev_total = time.monotonic() - started
        except websockets.ConnectionClosed:
            break
        except Exception:
            await websocket.send(traceback.format_exc())
            await websocket.close(
                code=robolab.INTERNAL_ERROR, reason='Internal server error. Traceback included in previous frame.'
            )
            raise


def serve_concurrent(adapter: robolab.RoboLabPolicy, *, host: str, port: int, metadata: dict[str, Any]) -> None:
    """`robolab.serve`, with new captions encoded on a thread of their own.

    The policy calls stay on the event loop's thread, the one that warmed the policy up, as in BFL's server: the
    compiled DiT's CUDA graphs belong to the thread that captured them, and the calls never overlap.
    """
    policy = adapter.policy
    encoder_pool = ThreadPoolExecutor(1, thread_name_prefix='flux-caption')

    def encode(caption: str) -> None:
        # Grad mode is per thread: the policy's own calls run under no_grad, and so must this one.
        with torch.no_grad():
            policy._context(caption, policy.device)

    # Captions this server has encoded. A call with one of them skips the encoder's queue, so it never waits behind
    # another session's new caption. Should the policy's bounded cache drop one, the call encodes it again itself.
    encoded: set[str] = set()

    async def prepare(caption: str) -> None:
        if caption not in encoded:
            await asyncio.get_running_loop().run_in_executor(encoder_pool, encode, caption)
            encoded.add(caption)

    async def main() -> None:
        async def handler(websocket):
            await _handle(websocket, adapter, metadata, prepare)

        async with websockets.asyncio.server.serve(handler, host, port, compression=None, max_size=None) as server:
            await server.serve_forever()

    asyncio.run(main())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Serve FLUX 3 Action's DROID policy with BFL's server.")
    parser.add_argument('--checkpoint', required=True, help='a Hugging Face repository id or a local directory')
    parser.add_argument('--revision', help='the repository commit')
    parser.add_argument('--subfolder', help='the policy package in the repository, e.g. variants/gd')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=9000)
    parser.add_argument(
        '--cpu-text-encoder',
        action='store_true',
        help='keep the 8.9 GB text encoder on the CPU and encode each new caption there, to share the GPU',
    )
    parser.add_argument(
        '--num-inference-steps', type=int, help="replace the package's sampling steps; each step is one DiT pass"
    )
    args = parser.parse_args(argv)

    # FOOTGUN: without this capture the warm-up dies on "Inplace update to inference tensor outside
    # InferenceMode" as it captures the DiT's CUDA graph, in `serve-robolab` too. The graph lives for the run.
    first_graph = torch.cuda.CUDAGraph()
    with torch.cuda.graph(first_graph):
        torch.zeros(1, device='cuda')

    # The defaults of `serve-robolab`: DiT in bfloat16, compiled, one warm-up request before the bind.
    # The text encoder waits on the CPU while the DiT packs: the packing peak and its 8.9 GB overflow a 32 GB card.
    policy = robolab.load_serving_policy(
        args.checkpoint,
        revision=args.revision,
        subfolder=args.subfolder,
        device='cuda',
        dtype='bfloat16',
        offload_text_encoder=True,
        settings=None if args.num_inference_steps is None else {'num_inference_steps': args.num_inference_steps},
    )
    if args.cpu_text_encoder:
        # BFL's offload keeps the encoder on the CPU but moves it to the GPU for each new caption, which needs
        # 8.9 GB free at that moment. Clearing the flag leaves the encoder where it is: it runs on the CPU (its
        # inputs follow its weights), and the policy moves the context to the GPU and caches it per caption.
        policy._offload_text_encoder = False
        # A CPU without bfloat16 units runs float32 3.5x faster: a new caption takes about 2 s, not 6 s, on 14
        # cores. The encoder still returns its context in bfloat16, and it differs from the bfloat16 one by <1%.
        policy.text_encoder.model.float()
        # The load and the warm-up leave cached blocks that another process on this GPU could use.
        torch.cuda.empty_cache()
    else:
        policy.set_text_encoder_offload(False)
    metadata = {
        'checkpoint': args.checkpoint,
        'revision': args.revision,
        'subfolder': args.subfolder,
        'serving_setup': policy.serving_setup,
    }
    # The bind comes after the warm-up, because an open port tells `server.py` that the model can serve.
    adapter = robolab.RoboLabPolicy(policy)
    if args.cpu_text_encoder:
        serve_concurrent(adapter, host=args.host, port=args.port, metadata=metadata)
    else:
        robolab.serve(adapter, host=args.host, port=args.port, metadata=metadata)


if __name__ == '__main__':
    main()
