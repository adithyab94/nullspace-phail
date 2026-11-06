"""Download the iTHOR train scenes one at a time, before parallel workers would fetch them at once."""

from pathlib import Path

exec(open(Path(__file__).with_name('net_patch.py')).read())

from gen_demos import ITHOR_TRAIN_HOUSES  # noqa: E402
from molmo_spaces.utils.lazy_loading_utils import install_scene_from_source_index  # noqa: E402

for house in ITHOR_TRAIN_HOUSES:
    install_scene_from_source_index('ithor', house)
    print('installed', house, flush=True)
