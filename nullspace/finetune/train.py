"""Fine-tune MolmoBot-DROID with the MolmoBot trainer.

Run it from the `MolmoBot/MolmoBot` dir of `allenai/MolmoBot`, with the arguments of `launch_scripts/train_molmobot.py`.
"""

import sys
from os.path import join

sys.path.insert(0, 'launch_scripts')

import train_molmobot  # noqa: E402
from olmo.models.model_config import BaseModelConfig  # noqa: E402


def checkpoint_model(checkpoint: str, model: str):
    return BaseModelConfig.load(join(checkpoint, 'config.yaml'), key='model')


# HACK: the stock `get_model` reads the config of a base Molmo checkpoint and builds a new MolmoBot config from it.
# It fails on a MolmoBot checkpoint, so this reads the MolmoBot config of the checkpoint as it is.
train_molmobot.get_model = checkpoint_model

if __name__ == '__main__':
    train_molmobot.main()
