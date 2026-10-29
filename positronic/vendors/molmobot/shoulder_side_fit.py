"""Fits the head of ``ShoulderSide`` on MolmoBot-Data left shoulder frames, and writes ``shoulder_side.npz``.

It downloads the validation episodes of the given configs one house at a time, by byte range, samples frames of
each ``droid_shoulder_light_randomization`` video, and fits a logistic regression of each frame against its mirror
image. It reports the accuracy over held-out houses before it fits on all of them.

    uv run --with scikit-learn --with av --with zstandard --with pyarrow \\
        python -m positronic.vendors.molmobot.shoulder_side_fit --backbone=resnet18-f37072fd.pth
"""

import argparse
import io
import tarfile
import urllib.request
from pathlib import Path

import av
import numpy as np
import pyarrow.parquet as pq
import zstandard
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from positronic.vendors.molmobot.policy import SHOULDER_SIDE_HEAD, ShoulderSide

_DATA = 'https://huggingface.co/datasets/allenai/molmobot-data/resolve/main'
_SHOULDER = 'droid_shoulder_light_randomization'


def _fetch(url: str, start: int | None = None, size: int | None = None) -> bytes:
    request = urllib.request.Request(url)
    if start is not None:
        request.add_header('Range', f'bytes={start}-{start + size - 1}')
    with urllib.request.urlopen(request) as response:
        return response.read()


def _house_frames(config: str, houses: int, per_video: int):
    index = pq.read_table(io.BytesIO(_fetch(f'{_DATA}/{config}/val_pkgs-00000-of-00001.parquet'))).to_pandas()
    for row in index[index.path.str.contains('house')].head(houses).itertuples():
        shard = f'{_DATA}/{config}/val_shards/{row.shard_id:05d}.tar'
        package = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(_fetch(shard, row.offset, row.size)))
        with tarfile.open(fileobj=package, mode='r|') as tar:
            for member in tar:
                if member.isfile() and _SHOULDER in member.name and member.name.endswith('.mp4'):
                    with av.open(io.BytesIO(tar.extractfile(member).read())) as video:
                        frames = [f.to_ndarray(format='rgb24') for f in video.decode(video=0)]
                    for i in np.linspace(0, len(frames) - 1, per_video).astype(int):
                        yield f'{config}/{row.path}', frames[i]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backbone', required=True, help='torchvision resnet18-f37072fd.pth')
    parser.add_argument('--configs', nargs='+', default=['FrankaPickOmniCamConfig', 'FrankaPickAndPlaceOmniCamConfig'])
    parser.add_argument('--houses', type=int, default=150)
    parser.add_argument('--per-video', type=int, default=4)
    parser.add_argument('--out', type=Path, default=SHOULDER_SIDE_HEAD)
    args = parser.parse_args()

    side = ShoulderSide(args.backbone, head_path=None)
    groups, left, mirrored, batch = [], [], [], []

    def flush():
        frames = [f for _, f in batch]
        left.append(side.features(frames))
        mirrored.append(side.features([f[:, ::-1] for f in frames]))
        groups.extend(g for g, _ in batch)
        batch.clear()

    for config in args.configs:
        for item in _house_frames(config, args.houses, args.per_video):
            batch.append(item)
            if len(batch) == 64:
                flush()
    if batch:
        flush()

    left, mirrored = np.concatenate(left), np.concatenate(mirrored)
    x, y = np.r_[left, mirrored], np.r_[np.ones(len(left)), np.zeros(len(left))]
    _, house = np.unique(groups, return_inverse=True)
    correct = []
    for train, test in GroupKFold(5).split(x, y, np.r_[house, house]):
        head = LogisticRegression(C=0.1, max_iter=5000).fit(x[train], y[train])
        test = test[test < len(left)]
        correct += list(head.decision_function(left[test]) > head.decision_function(mirrored[test]))
    print(f'{len(left)} frames of {house.max() + 1} houses: held-out houses pick the left view {np.mean(correct):.3f}')

    head = LogisticRegression(C=0.1, max_iter=5000).fit(x, y)
    np.savez(args.out, coef=head.coef_.astype(np.float32), intercept=np.float32(head.intercept_[0]))
    print(f'wrote {args.out}')


if __name__ == '__main__':
    main()
