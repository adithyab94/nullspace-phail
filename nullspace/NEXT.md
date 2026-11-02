# Next submission: 3 Nov 2026 onwards (one a day)

2 Nov's results are in `journal.md`, Day 5: MolmoBot-Img-DROID scored 0.584, below MolmoBot-DROID lead6
(0.619, 0.603, 0.625). Settings have plateaued at 0.60-0.625 and one run is noisy by about ±0.02, so a daily
slot spent on a settings tweak tells us nothing.

Default daily submission until a fine-tuned model exists: **MolmoBot-DROID lead6**.

```bash
positronic eval run \
  --policy-image=docker.io/adibrao/nullspace-policy@sha256:67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0 \
  --transaction-key=nullspace-v6-lead6-<YYYYMMDD>
```

Skipping a day costs nothing on the board (best submission counts). Use the slot when there is something new to
test: the open/close fine-tune (`HANDOVER.md`, "After that").
