"""Serve FLUX 3 Action's DROID policy with Black Forest Labs' own server, for `server.py` on this machine.

It runs in BFL's own environment, so it imports nothing from positronic.

Usage
  python -P backend.py --checkpoint black-forest-labs/flux-3-action-droid --revision <commit> \
      --subfolder variants/gd [--port 9000]
"""

import argparse

import torch
from flux_action.serving import robolab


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
    robolab.serve(robolab.RoboLabPolicy(policy), host=args.host, port=args.port, metadata=metadata)


if __name__ == '__main__':
    main()
