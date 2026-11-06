"""Save the weights that a MolmoBot fine-tune trained, in bfloat16, for the `action_expert` of the policy server.

Args: step_dir out_file. `step_dir` is a checkpoint that the trainer saved. Run it from the `MolmoBot/MolmoBot` dir.
"""

import sys

import torch
from olmo.train.checkpointer import load_model_state
from olmo.train.trainer_config import TrainConfig


def main() -> None:
    step, out = sys.argv[1], sys.argv[2]
    cfg = TrainConfig.load(f'{step}/config.yaml')
    with torch.device('meta'):
        model = cfg.model.build_model()
    frozen = set()
    for tuned, params in (
        (cfg.ft_connector, model.get_connector_parameters()),
        (cfg.ft_vit, model.get_vit_parameters()),
        (cfg.ft_llm, model.get_llm_parameters()),
    ):
        if not tuned:
            frozen |= {id(p) for p in params}
    trained = {name for name, p in model.named_parameters() if id(p) not in frozen}
    model.to_empty(device='cpu')
    load_model_state(step, model)
    weights = {name: p.detach().to(torch.bfloat16) for name, p in model.named_parameters() if name in trained}
    torch.save(weights, out)
    print(f'{len(weights)} tensors, {sum(w.numel() for w in weights.values()) / 1e6:.0f} M parameters, in {out}')


if __name__ == '__main__':
    main()
