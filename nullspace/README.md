# Null Space: working from the Mac

Team **Null Space** in the Nebius × Positronic Physical AI Competition, registered as 29703969+adithyab94@users.noreply.github.com.
Questions: competition@phail.ai or the Discord.

## Set up (once)

```bash
# 1. The code
git clone -b molmobot-droid https://github.com/adithyab94/positronic-nullspace.git
cd positronic-nullspace

# 2. The positronic command
uv tool install --managed-python --python 3.13 'positronic @ git+https://github.com/Positronic-Robotics/positronic'

# 3. The API key: copy ~/.config/positronic-platform/config.json from the Linux machine to the same path on
#    the Mac, through a password manager or scp. Never paste it into a chat. Never rerun `register --rotate`:
#    that revokes the key on the other machine.
positronic eval list            # works when the key is in place

# 4. Docker Hub (Docker Desktop for Mac)
docker login -u adibrao

# 5. Nebius, for smoke tests
curl -sSL https://storage.eu-north1.nebius.cloud/cli/install.sh | bash
nebius profile create           # name phai, federation, tenant-<id>, project-<id>
```

## Images

| Tag | Digest | What |
|---|---|---|
| `molmobot-v2` | `sha256:eb75decd9ec7284687db3a258ea6380caff0d5078ce45cf0a5bfaf78b0652428` | MolmoBot-DROID, auto left shoulder, 8 of 16 steps per chunk |
| `molmobot-v3-replan4` | `sha256:dc648f019e64e3a7d355250692297285db1f25b58b7cedca0468e2f15caf3d05` | replans after 4 steps |
| `molmobot-v3-flow20` | `sha256:6d36f1b27c7283a2010c6510253d64aae1be7d57c840bb3e693003053cae0e62` | 20 flow-matching steps |
| `molmobot-v4-lead4` | `sha256:89d785f19b63d7655e74057f23df489f5002f17d191277def16caf40b8765751` | requests each chunk 4 steps early |
| `molmobot-v4-flow5` | `sha256:350db740323d40b87a9bbc3421cd7a33e4a1a0d73e9ba91d63f2c97999f7bd2a` | 5 flow-matching steps |
| `molmobot-v5-h16-flow5` | `sha256:861f9e3d048b92e88dd5f8ae5015e8a182b9bad503f59e074ee85e4cf6b02484` | executes all 16 steps, 5 flow steps |
| `molmobot-v5-h12-flow5` | `sha256:1de95553b91c188ac305b5e91b43aa46bce9654b790ab56eb6d60f961398b6b4` | executes 12 steps, 5 flow steps |
| `molmobot-v5-flow3` | `sha256:f19a57b3f313a7248778f5e71dd66e9ebc963f6cbfa24eaadd789c1241b766ff` | 3 flow-matching steps |
| `molmobot-v5-lead4-flow5` | `sha256:dc1e23943893b388a9a8db53842e290c12386e58429e92862c84492f146e31c8` | lead4 and 5 flow steps |
| `molmobot-v5-h16-flow5-nohist` | `sha256:c4770d6a39ec24cf780d0696fbc18a46e3a3e17876b45f313630ebd3b7196702` | as h16-flow5, without previous frames |
| `v6-h16-flow5-nohist-lead4` | `sha256:2a5ffd454afb00a998b52502cf681633ef670ad885a794154387799a4daf9ad5` | nohist, requests each chunk 4 steps early, drops 4 |
| `v6-h16-flow5-nohist-lead6` | `sha256:67042a2210799b71da0fdc802c6b1a67f84ada9763a37a4548effc249d6480e0` | nohist, requests each chunk 6 steps early, drops 6 |
| `v6-h16-flow3-nohist-lead4` | `sha256:55f98592239fc829f3470739f3269a8b4a449fa5010385981ca0381e36de2dcb` | as nohist-lead4, 3 flow steps |
| `v6-h12-flow5-nohist` | `sha256:8ce67be9d78fb612be43679452d27ee8adaaca8aef4de29a9e884738186b3a49` | nohist, executes 12 steps |
| `v7-img-h16-flow5-nohist-lead6` | `sha256:5b38555ad3fadb35126d4dc5df3555518de141619c2d1715f83405b621326227` | **MolmoBot-Img-DROID** weights (full recipe), lead6 |
| `v7-img-h16-flow5-nohist-lead4` | `sha256:0c2799d94e585e31781eecc84f38b2c1b6385dc01bc55740a0445b4a9c2e0477` | Img-DROID, lead4 (patch on the above) |
| `v7-img-lead4-flow5-nohist` | `sha256:d4e7882680cab7005a2d5c6368165fe559cc63877a885f8fc1249d58f1244750` | Img-DROID, executes 8 steps, lead4 |
| `v8-h16-flow5-nohist-lead6-fps20` | `sha256:e9cbd7f2b444748e88d9d443f0454794621ed8ffcab9bd3e36a5750765613526` | lead6 at 20 commands a second: the arm moves 4/3 as fast |
| `v8-h16-flow5-nohist-lead6-fps25` | `sha256:dacfaf61fc97d5797b5073cb64925c5ca378eac782a58132b53a2221e8a3981e` | lead6 at 25 commands a second: the arm moves 5/3 as fast |
| `v8-h16-flow5-nohist-lead6-fps17.5` | `sha256:29598e0899d039e8f7127bf3a78264510b9f9c8b653f68cce1a2b892f7b1d998` | lead6 at 17.5 commands a second |
| `router-v1-molmobot-pi05` | `sha256:752fd9f5a4a1b48ec93a7bb186651c6f1a3525b0bb4d457d75117ccb565d9782` | Broken: crashed at setup (olmo deps in openpi venv). Use router-v2 |
| `router-v2-molmobot-pi05` | `sha256:ad6866b4f8adfec72a7d312a0a4594d376c820999a065f387d34f9d4dfff6f90` | MolmoBot for MolmoSpaces sessions, pi0.5 DROID jointpos for all others (`positronic/vendors/router`); venv fix |
| `nullspace-flux:molmobot-flux-v1` | `sha256:f856765492361b88512e911ef86e15053c2ebf3ed4033ec6dd064196f2d4ee03` | MolmoBot for MolmoSpaces, FLUX 3 Action gd-fp8r (CPU float32 text encoder) elsewhere; private repository `docker.io/adibrao/nullspace-flux` |
| `nullspace-flux:molmobot-flux-v2` | `sha256:431076dff4bffc9575d6a22146e1c13cdb860abc5a02970cf4213474a486584c` | router-v3: MolmoBot for MolmoSpaces sessions with a generated instruction, FLUX gd-fp8r for the rest (MolmoSpaces lab tasks, RoboLab, real robot); new captions encoded off the event loop; private repository |
| `nullspace-flux:molmobot-flux-v3` | `sha256:7e9232c1a2e5a1d98032c2498a8a1a23a33fd651058c6a4bc7be3148bc2f7b13` | router-v3 with the verb-only MolmoSpaces pattern (v2's pattern missed pick-mini); submitted to the v5 set 27 Nov; private repository |
| `v8-h16-flow5-nohist-lead6-fps22.5` | `sha256:fce195f3487ba0667953fa075ad7f0b2fac38edf3c3eea44931b321bfcb9dc88` | lead6 at 22.5 commands a second |
| `v8-h16-flow5-nohist-lead6-fps30` | `sha256:b819d8782bca2d2a6a536770594709dbcb777c2ec14b875dc45d3cc1e219147e` | lead6 at 30 commands a second: twice as fast |
| `v9-h16-flow5-nohist-lead6-fps16-25` | `sha256:3c8f073b9e551d02df6cb6ca60826e83ea46e2bb72e5d4ce1672a0ddd1d7001b` | lead6 at 16.25 commands a second |
| `v9-h16-flow5-nohist-lead6-fps18-75` | `sha256:5c02eae87c4b2f8d62a4da0ed683dbb9a1bf019ebf7069b742837fc828fc96ea` | lead6 at 18.75 commands a second |
| `v9-h16-flow5-nohist-lead4-fps17-5` | `sha256:431ff94ff706add25f6573048c2d011750a79879007e2a81fa75a2c9ae04b2db` | lead4 at 17.5 commands a second |
| `v10-h16-flow5-nohist-rtc10-fps17-5` | `sha256:d2e2ad8c576e5709fce76ef65860ae01dd3ffd6ff5fd305e7233dd936e7b4c22` | `RTCSchedule` at 17.5 commands a second, a call each 10 steps |
| `v10-h16-flow5-nohist-rtc12-fps17-5` | `sha256:28e6bf00b66afcab64d8fbf18b588ba3dca41caec0eb931be3623e4a6f6d4bd5` | `RTCSchedule` at 17.5 commands a second, a call each 12 steps |
| `v11-ft-openclose-s2000-lead6-fps17-5` | `sha256:73ee2509268b02b3eb3e19bf2ebc40be0cffa94072c4eb300029f8c0ff1ea9d4` | lead6 at 17.5 commands a second, with the action expert of the open and close fine-tune at step 2000 |
| `v12-lead6-fps17-5-noise0` | `sha256:eda139c2cbd8740be38d22877c5f4c260dab6be15f90b662433f981e2c074737` | lead6 at 17.5 commands a second, initial flow noise times 0 |
| `v12-lead6-fps17-5-noise0_5` | `sha256:9ab3a24c150539725d4d525d89a14e59e1e3325c89a4943bccbb04cd7f603d32` | lead6 at 17.5 commands a second, initial flow noise times 0.5 |
| `v12-lead6-fps17-5-noise0_75` | `sha256:ce238d8c3689b21372814f4da6527806fd54cf7c97a31d4b448ac1916e563f2e` | lead6 at 17.5 commands a second, initial flow noise times 0.75 |
| `nullspace-flux:v1-gd-fp8r-3cam` | `sha256:d0f73914669971b28b5d1b339ab8e9d11bd7be460baf11b05628771c27e13689` | FLUX 3 Action DROID, `variants/gd-fp8r`, `droid_3cam`; private repository `docker.io/adibrao/nullspace-flux` |
| `nullspace-flux:v2-gd-fp8r-3cam-rtc20` | `sha256:ee06daa428f5bf44248aa4250225fcebfe54828e24d9da6e27c666f1a7c36f67` | v1 with `RTCSchedule`: a call each 20 steps of the 32-step chunk (`droid_3cam_rtc20`); built with `docker/Dockerfile.patch-flux3-action` |

All are `docker.io/adibrao/nullspace-policy:<tag>`. Each scored submission's `result.json` and `policy.log`
are in `nullspace/results/<submission id>-<image>/`. GR00T N1.7 DROID baseline:
`sha256:b3055a6ccc373b4806f922a656d72aeb22b4e2f6d8e7bdc2f1e8fa035eec7183`, scored 0.225.

## Make a new variant on the Mac

A change to `positronic/` (the wrapper, the codec, a new pipeline in `positronic/vendors/molmobot/server.py`)
builds and pushes in under a minute with the patch recipe. It has no `RUN` step, so the arm64 Mac needs no emulation, and it
does not download the 12 GB of weights:

```bash
docker buildx create --use --name patch --driver docker-container   # once
docker buildx build --platform linux/amd64 --provenance=false --sbom=false \
    -f docker/Dockerfile.patch-molmobot-droid --build-arg PIPELINE=<command in server.py COMMANDS> \
    -t docker.io/adibrao/nullspace-policy:<new tag> --push .
docker buildx imagetools inspect docker.io/adibrao/nullspace-policy:<new tag> | grep Digest
```

The patch recipe takes `--build-arg BASE=<image@digest>` to layer onto another base, such as the Img-DROID image.

A change to the dependencies or to the weights needs the full recipe, `docker/Dockerfile.serve-molmobot-droid`.
It needs an amd64 machine with about 60 GB of disk: a Nebius VM, not the Mac.

## Smoke test on Nebius (about $1.30, 25 min)

```bash
uv run positronic/cli/examples/nebius_competition/serverless_eval.py --profile=phai \
    --subnet-id=vpcsubnet-<id> \
    --policy-image=docker.io/adibrao/nullspace-policy@sha256:<digest>
```

`--eval=molmo.franka_pick_mini` runs 20 episodes. Keep the Mac awake: a stopped command leaves the endpoint
billing. `nebius --profile phai ai endpoint list` finds a left one.

## Submit

Through 2 Nov: 5 submissions a day. After: 1 a day. The day resets at 00:00 UTC. A refused submission does not
count; a platform fault is given back.

```bash
positronic eval run --policy-image=docker.io/adibrao/nullspace-policy@sha256:<digest> \
    --transaction-key=nullspace-<tag>-$(date -u +%Y%m%dT%H%M%S)
positronic eval status --id <submission id>      # pending → provisioning → evaluating → finished, ~2 h
positronic eval list
```

Always pin by digest. `episodes 0/0` is normal for an image submission. The status links (result, policy_log,
diagnostics) expire after 15 minutes: run `status` again for fresh ones. The policy log shows lines
`Session ...: left shoulder is view N, scores [...]`.

## A run's episodes

```bash
python -I nullspace/tools/artifacts.py <submission id> '/static\.json$' meta-<tag>   # 320 small files
python nullspace/tools/episode_stats.py meta-<tag>     # wait per call, arm's moving share, camera order
```

Run `artifacts.py` with the Python of the `positronic` tool (`$(dirname $(readlink -f $(which positronic)))/python`):
it imports `platform_client` and reads the API key from the config file, without printing it.

## Scores

| Submission | Image | Primary | pick /116 | pick-and-place /128 | next-to /16 | open /30 | close /30 |
|---|---|---|---|---|---|---|---|
| `134867ae31339759` | GR00T N1.7 DROID | 0.225 | 30 | 15 | 3 | 3 | 21 |
| `221a6f83206899e1` | `molmobot-v2` | 0.431 | 61 | 63 | 0 | 0 | 14 |
| `58c5eb8789d8012e` | `molmobot-v3-flow20` | 0.322 | 53 | 37 | 0 | 1 | 12 |
| `7440b8a8e4299b51` | `molmobot-v3-replan4` | 0.203 | 41 | 12 | 0 | 1 | 11 |
| `116fd788ff9b01fc` | `molmobot-v4-lead4` | 0.475 | 64 | 68 | 0 | 5 | 15 |
| `5bef2a0664f702a5` | `molmobot-v4-flow5` | 0.531 | 71 | 82 | 0 | 2 | 15 |
| `1cbc7c49b42dde74` | `molmobot-v5-h16-flow5` | 0.534 | 68 | 83 | 2 | 4 | 14 |
| `4ba1e704a4fae989` | `molmobot-v5-h12-flow5` | 0.534 | 69 | 82 | 1 | 2 | 17 |
| `d7bdaecba1021ca` | `molmobot-v5-h16-flow5-nohist` | 0.600 | 77 | 87 | 3 | 6 | 19 |
| `3333c9b7458b4f22` | `molmobot-v5-flow3` | 0.531 | 74 | 80 | 0 | 2 | 14 |
| `5a7a7bb9f9832fce` | `molmobot-v5-lead4-flow5` | 0.566 | 76 | 87 | 1 | 2 | 15 |
| `ae68dec5277c5b3` | `v6-h16-flow5-nohist-lead4` | 0.597 | 79 | 87 | 2 | 3 | 20 |
| `25182f98aa1f9a2e` | `v6-h16-flow5-nohist-lead6` | **0.619** | 79 | 88 | 7 | 5 | 19 |
| `627849afa3a6702f` | `v6-h16-flow3-nohist-lead4` | 0.594 | 82 | 85 | 3 | 3 | 17 |
| `5d562a0221f19332` | `v6-h12-flow5-nohist` | 0.569 | 71 | 88 | 2 | 4 | 17 |
| `728f2077a8f03db1` | `v6-h16-flow5-nohist-lead6` (rerun) | 0.603 | 81 | 87 | 3 | 5 | 17 |
| `cf646db57fb3d76` | `v7-img-h16-flow5-nohist-lead6` (Img-DROID) | 0.584 | 82 | 84 | 1 | 4 | 16 |
| `1c142769059d85b4` | `v6-h16-flow5-nohist-lead6` (rerun 2) | **0.625** | 86 | 90 | 3 | 4 | 17 |
| `2409dd1e161c86b` | `molmobot-v5-h16-flow5-nohist` (rerun) | 0.597 | 85 | 87 | 1 | 2 | 16 |
| `6bb5c83b1930b5a2` | `v6-h16-flow5-nohist-lead4` (rerun) | 0.613 | 75 | 93 | 3 | 4 | 21 |
| `2735d2a09edd4190` | `v6-h16-flow5-nohist-lead6` (rerun 3) | 0.591 | 81 | 84 | 2 | 4 | 18 |
| `12e16d3a8d442508` | `v8-h16-flow5-nohist-lead6-fps20` | **0.628** | 86 | 88 | 4 | 7 | 16 |
| `790d827cdac6d68` | `v8-h16-flow5-nohist-lead6-fps25` | 0.591 | 78 | 85 | 5 | 5 | 16 |
| `2b78ec5d41c8e26f` | `v8-h16-flow5-nohist-lead6-fps17.5` | **0.650** | 85 | 93 | 5 | 6 | 19 |
| `90660f4325a3d63` | `v8-h16-flow5-nohist-lead6-fps20` (rerun) | 0.613 | 81 | 90 | 3 | 3 | 19 |
| `6f471b3ecd67c995` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun) | 0.638 | 82 | 94 | 4 | 5 | 19 |
| `7b86c07eec5f599f` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 2) | 0.609 | 75 | 93 | 7 | 4 | 16 |
| `66c101e78c2f9548` | `v9-h16-flow5-nohist-lead6-fps16-25` | 0.591 | 75 | 90 | 2 | 2 | 20 |
| `3ee9c1f60f1c6bd6` | `v9-h16-flow5-nohist-lead6-fps18-75` | 0.569 | 77 | 81 | 3 | 5 | 16 |
| `3a24dd62bc3e83b2` | `v9-h16-flow5-nohist-lead4-fps17-5` | 0.628 | 83 | 88 | 5 | 5 | 20 |
| `7f50e2cf81f996da` | `v10-h16-flow5-nohist-rtc10-fps17-5` | 0.619 | 80 | 90 | 3 | 6 | 19 |
| `6854207da56f9d44` | `v10-h16-flow5-nohist-rtc10-fps17-5` (rerun) | 0.559 | 68 | 89 | 2 | 3 | 17 |
| `2152ab2574283d4b` | `v10-h16-flow5-nohist-rtc12-fps17-5` | 0.597 | 74 | 91 | 5 | 2 | 19 |
| `74026c778fe6ae89` | `v10-h16-flow5-nohist-rtc12-fps17-5` (rerun) | 0.616 | 82 | 87 | 5 | 3 | 20 |
| `7663c1ac13347b06` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 3) | 0.609 | 81 | 87 | 4 | 3 | 20 |
| `201d2e1ba1953a4c` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 4) | 0.638 | 84 | 92 | 5 | 6 | 17 |
| `4b78c7d21ebe97f6` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 5) | 0.581 | 80 | 82 | 4 | 2 | 18 |
| `539103fee1347654` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 6) | 0.578 | 79 | 84 | 2 | 2 | 18 |
| `7ed65398eec7a73e` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 7) | 0.575 | 73 | 88 | 2 | 2 | 19 |
| `5ce3ccbb22865bbf` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 8) | 0.650 | 81 | 98 | 4 | 5 | 20 |
| `652539baee65aa5b` | `v11-ft-openclose-s2000-lead6-fps17-5` | 0.513 | 70 | 69 | 3 | 4 | 18 |
| `2952de2a268823b0` | `v11-ft-openclose-s2000-lead6-fps17-5` (rerun) | 0.500 | 66 | 72 | 2 | 3 | 17 |
| `21963b4d5d85eb4c` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 9) | 0.603 | 82 | 85 | 3 | 4 | 19 |
| `574f05c0de570951` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 10) | 0.628 | 80 | 88 | 6 | 7 | 20 |
| `1b77728583ef2e3` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 11) | 0.616 | 75 | 92 | 2 | 7 | 21 |
| `2115e05381b46e93` | `v12-lead6-fps17-5-noise0_5` | 0.572 | 76 | 84 | 4 | 3 | 16 |
| `49680895c9fa89a` | `v12-lead6-fps17-5-noise0_5` (rerun) | 0.566 | 77 | 83 | 4 | 2 | 15 |
| `3fdbe05d200b8bea` | `v12-lead6-fps17-5-noise0` | 0.563 | 76 | 81 | 4 | 4 | 15 |
| `319b0f1a06650f58` | `v12-lead6-fps17-5-noise0_75` | 0.628 | 87 | 85 | 6 | 4 | 19 |
| `332e36d73023482d` | `v8-h16-flow5-nohist-lead6-fps17.5` (rerun 12) | 0.594 | 74 | 91 | 3 | 4 | 18 |
| `2b7a5b99eb32bd61` | `nullspace-flux:v1-gd-fp8r-3cam` (FLUX 3 Action) | 0.366 | 44 | 41 | 0 | 10 | 22 |
| `125173183a7e5a35` | `nullspace-flux:v2-gd-fp8r-3cam-rtc20` (FLUX 3 Action, RTC) | 0.163 | 14 | 15 | 1 | 1 | 21 |
| `4dcaa0443fafac05` | `nullspace-flux:v1-gd-fp8r-3cam` (stage 2; RoboLab 0.486, Total 0.407) | 0.328 | 42 | 36 | 1 | 4 | 22 |

Per-family counts: `python3 nullspace/tools/families.py nullspace/results/*`. Fetch a finished run's files with
`nullspace/tools/fetch_result.sh <submission id> <tag>`.

The leaderboard on 2026-11-01, 01:56 UTC: **Null Space 1st with 0.619**; Lev Kozlov 0.591, Natural Intelligence
0.566, AastikRajan 0.559, Joki 0.453.

## What we know

- **The eval charges inference time to the episode** (`charge_inference_time`, on by default): while the model
  infers, the sim clock runs and the arm holds its last target. More calls (replan4) or slower calls (flow20)
  lost a third to a half of the score. `droid_lead4` requests each chunk before the one in play ends, and
  every image from it logs each session's inference mean and max: `Session ...: N calls, inference mean ...`.

- The two shoulder cameras come in an order drawn per episode. v2's detector chose view 0 in 215 episodes and
  view 1 in 106, each with a score margin of about 30, so a pinned slot would be wrong a third of the time.
- MolmoBot-Data has no Franka open or close data, and AllenAI publishes no Franka checkpoint for them: only
  RBY1 door opening. Next-to data exists and its task wording matches the eval's, so next-to 0/16 is the model.
- Other AllenAI Franka checkpoints: `MolmoBot-Pi0-DROID`, `MolmoBot-Img-DROID`, `MolmoBot-SPOC-DROID`.
- Routing open and close to GR00T in one image was set aside: GR00T needs its own Python environment, sends
  its client stack before the task is known, and the two models would be near the 24 GB GPU limit.
- The upside left is in open, close and next-to: 76 episodes, 14 of them won. Fine-tuning MolmoBot on scripted
  MolmoSpaces open and close demos is the work for the next weeks.
