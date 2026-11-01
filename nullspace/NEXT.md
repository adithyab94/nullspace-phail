# Next submissions: 1 Nov 2026

Status on 31 Oct, 21:45 UTC: best `h16_flow5_nohist`, 0.600, 1st on the board (Lev Kozlov 0.591, Natural
Intelligence 0.5625). Results and reasoning: `journal.md`, Day 3.

The count resets at 00:00 UTC (01:00 CET). 1 and 2 Nov have 5 slots each; from 3 Nov, 1 a day.

## What is left to win

- The arm moves for 74% of a failed episode. Each call still idles 0.37 s, about 5.5 steps at 15 fps.
- lead4 gained twice (+0.044 on v2, +0.035 on flow5), so requesting the next chunk early is the one proven
  lever not yet on `nohist`.
- After that, speed is almost used up, and the score is the model's skill.

## The four, submit together

All four were built with the patch recipe and checked offline: each reaches `RuntimeError: MolmoBot found no
CUDA GPU.`

| # | Command (`server.py`) | Digest | Hypothesis |
|---|---|---|---|
| 1 | `droid_h16_flow5_nohist_lead4` | `2a5ffd454afb…` | lead4's gain adds to nohist: about 4 of the 5.5 idle steps are covered |
| 2 | `droid_h16_flow5_nohist_lead6` | `67042a221079…` | Covering all the idle steps beats the 2 extra dropped steps (each call executes 10 steps, not 12) |
| 3 | `droid_h16_flow3_nohist_lead4` | `55f98592239f…` | With lead, a 40 ms faster call leaves less idle time; flow3 matched flow5 in quality on 31 Oct |
| 4 | `droid_h12_flow5_nohist` | `8ce67be9d78f…` | With fresh frames, replanning every 12 steps beats every 16 (with history, they tied) |

```bash
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:2a5ffd454afb00a998b52502cf681633ef670ad885a794154387799a4daf9ad5 --transaction-key=nullspace-v6-h16-flow5-nohist-lead4-20261101
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0 --transaction-key=nullspace-v6-h16-flow5-nohist-lead6-20261101
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:55f98592239fc829f3470739f3269a8b4a449fa5010385981ca0381e36de2dcb --transaction-key=nullspace-v6-h16-flow3-nohist-lead4-20261101
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:8ce67be9d78fb612be43679452d27ee8adaaca8aef4de29a9e884738186b3a49 --transaction-key=nullspace-v6-h12-flow5-nohist-20261101
```

The transaction keys make a repeated command return the same submission, not a new one.

## The fifth: hold it for the afternoon

The four finish about 1.5 h after they start. Then use the fifth for one of these:

- **A combination of the winners** (for example `h12` with lead4, if both 1 and 4 win). I build it in a
  minute, and you submit it.
- **If nothing wins: rerun `nohist` unchanged** to measure the noise. Every gain so far except nohist is under
  0.04, and one run's standard error is about 0.027. Knowing the noise decides whether 2 Nov chases small gains
  or something else.

```bash
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:c4770d6a39ec24cf780d0696fbc18a46e3a3e17876b45f313630ebd3b7196702 --transaction-key=nullspace-v6-nohist-rerun-20261101
```

## Not this round, and why

- **`torch.compile`**: the prompt length changes with the task text, so new shapes can recompile in the middle of
  a run. One call over 15 s fails the whole submission.
- **Batching across episodes**: the queue part of the wait is now about 0.13 s per call (0.37 s idle minus 0.235 s compute).
  Lead covers more of it, with no new code.
- **More flow steps**: flow3, flow5 and flow10 differ only through latency.

## Results (1 Nov, 01:55 UTC) and the fifth slot

lead6 0.619 (1st), lead4 0.597, flow3+lead4 0.594, h12 0.569. The scores have levelled off near 0.60.
Everything except h12 is within one run's noise of nohist.

Use the fifth slot to rerun lead6 unchanged. It is the cheapest way to learn the noise, which decides
whether 2 Nov's five should chase small gains or go to the model's skill. Being the board's best, it is also
the mid-season entry, so a second score for it is worth having.

```bash
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0 --transaction-key=nullspace-v6-lead6-rerun-20261101
```
