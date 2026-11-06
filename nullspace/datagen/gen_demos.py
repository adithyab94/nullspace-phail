"""Make open or close demos in iTHOR train houses and time them.

Args: open|close houses samples_per_house workers [out_dir]. `houses` is a comma list, or `train` for every
iTHOR train house. Run it with the Python of a `molmospaces` checkout that has `molmospaces-skip-unjointed.patch`
applied.
"""

import sys
import time
from pathlib import Path

# Workers are spawned processes that import this file again, so the patch stays outside the main guard.
exec(open(Path(__file__).with_name('net_patch.py')).read())

from molmo_spaces.data_generation.config.object_manipulation_datagen_configs import (  # noqa: E402
    FrankaCloseDataGenConfig,
    FrankaOpenDataGenConfig,
)
from molmo_spaces.data_generation.pipeline import ParallelRolloutRunner  # noqa: E402

# The iTHOR train split. The eval's iTHOR open and close benchmarks use the val split: 13 to 24 of each block.
ITHOR_TRAIN_HOUSES = [base + i for base in (0, 200, 300, 400) for i in range(1, 13)]


def main() -> None:
    kind, houses, samples, workers = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    houses = ITHOR_TRAIN_HOUSES if houses == 'train' else [int(h) for h in houses.split(',')]
    assert set(houses) <= set(ITHOR_TRAIN_HOUSES), 'Use only iTHOR train houses'
    cfg = (FrankaOpenDataGenConfig if kind == 'open' else FrankaCloseDataGenConfig)()
    cfg.task_sampler_config.house_inds = houses
    cfg.task_sampler_config.samples_per_house = samples
    cfg.num_workers = workers
    cfg.seed = 7
    out = Path(sys.argv[5]) if len(sys.argv) > 5 else Path(__file__).with_name('demos')
    cfg.output_dir = out / f'{kind}_{time.strftime("%Y%m%d_%H%M%S")}'
    cfg.output_dir.mkdir(parents=True)
    cfg.save_config()
    t = time.time()
    ok, total = ParallelRolloutRunner(cfg).run()
    print(f'RESULT {kind} houses={len(houses)} success={ok} total={total} seconds={time.time() - t:.0f}')


if __name__ == '__main__':
    main()
