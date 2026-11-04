# Next submissions: 4 Nov 2026, wave 2

**Status at 18:25 UTC.** Wave 1: fps20 0.628, fps25 0.591, so step 3 applies. Submitted fps17.5
`2b78ec5d41c8e26f` and fps20 again `90660f4325a3d63`. fps22.5 was not submitted: a bad image reference made an
errored submission that used the fifth slot (see `journal.md`, Day 6). The rule below is done.

Five slots a day until 9 Nov. Wave 1 (16:43 UTC) tests a faster arm: fps20 `12e16d3a8d442508`, fps25
`790d827cdac6d68`. The hypothesis is in `journal.md`, Day 6. Adithya approved this rule for wave 2 on
4 Nov; the Mac agent applies it without asking.

## The rule

S20 and S25 are the wave 1 scores. The lead6 mean is 0.610 (four runs).

1. If both are below 0.59: submit three lead6 reruns.
2. Else if S25 >= S20: submit fps30, fps25 again and fps22.5.
3. Else: submit fps17.5, fps20 again and fps22.5.

A wave 1 run that errored counts as below 0.59 and is not sent again. If wave 1 has not finished at 23:00 UTC,
use the scores so far. With no scores, use step 1. Submit everything before 00:00 UTC.

## Digests

All are `docker.io/adibrao/nullspace-policy@sha256:<digest>`.

| Variant | Digest |
|---|---|
| lead6 (fps 15) | `67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0` |
| fps17.5 | `29598e0899d039e8f7127bf3a78264510b9f9c8b653f68cce1a2b892f7b1d998` |
| fps20 | `e9cbd7f2b444748e88d9d443f0454794621ed8ffcab9bd3e36a5750765613526` |
| fps22.5 | `fce195f3487ba0667953fa075ad7f0b2fac38edf3c3eea44931b321bfcb9dc88` |
| fps25 | `dacfaf61fc97d5797b5073cb64925c5ca378eac782a58132b53a2221e8a3981e` |
| fps30 | `b819d8782bca2d2a6a536770594709dbcb777c2ec14b875dc45d3cc1e219147e` |

Use the transaction key `nullspace-v8-<variant>-20261104-w2[-<n>]`, so a repeated command does not make a
second submission.
