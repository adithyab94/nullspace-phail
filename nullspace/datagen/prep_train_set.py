"""Put generated demo runs in the layout of the MolmoBot trainer, and write its normalization stats file.

Args: checkpoint_config stats_out run_dir [run_dir ...]. Each run dir gets `train/house_*` and `val/house_*`;
`VAL_HOUSES` go to `val`. Each h5 file gets the video names that the trainer reads, and each split dir gets the
`valid_trajectory_index.json` of the trainer. The stats are the stats of the checkpoint, so the fine-tune keeps
its action scale.
"""

import json
import sys
from pathlib import Path

import h5py
import numpy as np
import yaml

# Train houses that we keep out of training to check the fine-tune. They are not eval houses.
VAL_HOUSES = (12, 212, 312, 412)


def split_run(run: Path) -> None:
    for split in ('train', 'val'):
        (run / split).mkdir(exist_ok=True)
    for house in sorted(run.glob('house_*')):
        split = 'val' if int(house.name.split('_')[1]) in VAL_HOUSES else 'train'
        house.rename(run / split / house.name)


def link_videos(h5: Path) -> dict[str, int]:
    """Write the video name of each camera in `obs/sensor_data`, and return the length of each complete trajectory.

    The generator writes the videos but leaves `obs/sensor_data` empty. A trajectory with a missing video, or with
    actions and states of different lengths, is left out.
    """
    batch = h5.stem.split('_', 1)[1]
    lengths = {}
    with h5py.File(h5, 'r+') as f:
        for traj in [k for k in f if k.startswith('traj_')]:
            g, idx = f[traj], int(traj.split('_')[1])
            names = {}
            for camera in g['obs/sensor_param']:
                for sensor in (camera, f'{camera}_depth'):
                    name = f'episode_{idx:08d}_{sensor}_{batch}.mp4'
                    if (h5.parent / name).is_file():
                        names[sensor] = name
            if set(g['obs/sensor_param']) - set(names):
                continue
            for sensor, name in names.items():
                if sensor not in g['obs/sensor_data']:
                    data = np.zeros(100, dtype=np.uint8)
                    data[: len(name)] = list(name.encode())
                    g['obs/sensor_data'].create_dataset(sensor, data=data)
            n = g['success'].shape[0]
            if all(g[k].shape[0] == n for k in ('actions/joint_pos', 'obs/agent/qpos', 'obs/agent/qvel')):
                lengths[traj] = n
    return lengths


def index_split(split: Path) -> int:
    index = {}
    for h5 in sorted(split.glob('house_*/trajectories_*.h5')):
        if lengths := link_videos(h5):
            index.setdefault(h5.parent.name, {})[str(h5.relative_to(split))] = lengths
    (split / 'valid_trajectory_index.json').write_text(json.dumps(index, indent=2))
    return sum(len(trajs) for house in index.values() for trajs in house.values())


def main() -> None:
    config, stats_out, runs = Path(sys.argv[1]), Path(sys.argv[2]), [Path(r) for r in sys.argv[3:]]
    stats = yaml.safe_load(config.read_text())['model']['robot_preprocessor']
    stats_out.write_text(yaml.safe_dump(stats, sort_keys=False))
    for run in runs:
        if not (run / 'train').is_dir():
            split_run(run)
        print(run.name, {s: index_split(run / s) for s in ('train', 'val') if (run / s).is_dir()})


if __name__ == '__main__':
    main()
