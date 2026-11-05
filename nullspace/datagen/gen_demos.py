"""Make open or close demos in iTHOR train houses and time them. Args: open|close houses samples [out_dir].

Run it with the Python of a `molmospaces` checkout that has `molmospaces-skip-unjointed.patch` applied.
"""
import sys
import time
from pathlib import Path

exec(open(Path(__file__).with_name('net_patch.py')).read())

from molmo_spaces.data_generation.config.object_manipulation_datagen_configs import (  # noqa: E402
    FrankaCloseDataGenConfig,
    FrankaOpenDataGenConfig,
)
from molmo_spaces.data_generation.pipeline import ParallelRolloutRunner  # noqa: E402

kind, houses, samples = sys.argv[1], [int(h) for h in sys.argv[2].split(',')], int(sys.argv[3])
cfg = (FrankaOpenDataGenConfig if kind == 'open' else FrankaCloseDataGenConfig)()
cfg.task_sampler_config.house_inds = houses
cfg.task_sampler_config.samples_per_house = samples
cfg.seed = 7
out = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(__file__).with_name('demos')
cfg.output_dir = out / f'{kind}_{time.strftime("%Y%m%d_%H%M%S")}'
cfg.output_dir.mkdir(parents=True)
cfg.save_config()
t = time.time()
ok, total = ParallelRolloutRunner(cfg).run()
print(f'RESULT {kind} houses={houses} success={ok} total={total} seconds={time.time() - t:.0f}')
