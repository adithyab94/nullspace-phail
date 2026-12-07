#!/usr/bin/env bash
# Pick fine-tune v2 of MolmoBot-DROID on a Linux GPU VM (what finetune_pick_colab.ipynb does).
#
# Usage: pick_on_vm.sh <work dir that holds ft/scripts/{train,extract_action_expert,prep_train_set}.py> [max steps]
# Action expert only; MolmoBot-Data TRAIN shards of pick and pick-and-place (never val: the benchmark scenes come from
# val); lr 1e-5; checkpoints every 500 steps. Writes <work dir>/out/action_expert_step*.pt and out/train.log, then
# powers the VM off. Safe to rerun: done steps are skipped.
set -euo pipefail
W=$(readlink -f "$1")
STEPS=${2:-1500}
OUT=$W/out
mkdir -p "$OUT"
cd "$W"
trap 'sudo shutdown -h +20' EXIT   # power off 20 min after the script ends, success or not

[ -d MolmoBot ] || git clone -q https://github.com/allenai/MolmoBot.git MolmoBot
git -C MolmoBot checkout -q 33c0ca7

command -v uv > /dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh; }
export PATH=$HOME/.local/bin:$PATH
[ -x venv/bin/python ] || uv venv -q -p 3.11 venv
export VIRTUAL_ENV=$W/venv PATH=$W/venv/bin:$PATH
uv pip install -q -e "MolmoBot/MolmoBot[train]" "omegaconf==2.3.0" decord zstandard datasets "huggingface_hub[cli]"
uv pip install -q torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name())"

[ -f ckpt/model.pt ] || hf download allenai/MolmoBot-DROID config.yaml model.pt \
    --revision cbe6ec358958d07ddfb20d3aa54e560e9e1b18c9 --local-dir ckpt > /dev/null
M=$W/mbdata
if [ ! -f "$M/.done" ]; then
  hf download allenai/molmobot-data bulk_download.py --repo-type dataset --local-dir "$W" > /dev/null
  for c in FrankaPickOmniCamConfig FrankaPickAndPlaceOmniCamConfig; do
    python bulk_download.py --config $c --part 0 --max_part_shards 2 --split train --yes "$M"
  done
  # The trainer needs a val/ dir: hold out the 4 highest-numbered TRAIN houses of each set (not eval scenes).
  for r in "$M/FrankaPickOmniCamConfig/part0" "$M/FrankaPickAndPlaceOmniCamConfig/part0"; do
    mkdir -p "$r/val"
    for h in $(ls "$r" | grep ^house_ | sort -t_ -k2 -n | tail -4); do mv "$r/$h" "$r/val/"; done
  done
  python ft/scripts/prep_train_set.py ckpt/config.yaml ft/stats.yaml \
      "$M/FrankaPickOmniCamConfig/part0" "$M/FrankaPickAndPlaceOmniCamConfig/part0"
  touch "$M/.done"
fi
du -sh "$M"

cd MolmoBot/MolmoBot
if ! ls "$W/run" 2>/dev/null | grep -q "step$STEPS$"; then
  torchrun --nproc_per_node=1 "$W/ft/scripts/train.py" "$W/ckpt" \
    --data_paths "$M/FrankaPickOmniCamConfig/part0" "$M/FrankaPickAndPlaceOmniCamConfig/part0" \
    --dataset_sample_rates 0.5 0.5 \
    --stats_path "$W/ft/stats.yaml" \
    --action_preset franka_joint --camera_preset franka_one_random_then_wrist \
    --seq_len 928 --n_obs_steps 2 --obs_step_delta 8 \
    --weighted_sampling --randomize_prompts --img_aug --furthest_camera_prob 0.5 \
    --device_batch_size 4 --global_batch_size 32 --num_workers 12 \
    --model.mm_preprocessor.use_frame_special_tokens=True --model.mm_preprocessor.max_frames=1 \
    --model.mm_preprocessor.image.crop_mode=resize --model.mm_preprocessor.image.max_images=4 \
    --model.mm_preprocessor.image.multi_image_pooling_w=2 --model.mm_preprocessor.image.multi_image_pooling_h=2 \
    --model.mm_preprocessor.image.single_frame=False --model.num_flow_timestamps=8 --model.same_noise_per_time=False \
    --model.llm.init_path=null --model.vision_backbone.vit.init_path=null \
    --data.packing=null --optimizer.action_expert_learning_rate=1e-5 \
    --max_duration=$STEPS --save_interval=500 --save_num_checkpoints_to_keep=4 \
    --save_folder="$W/run" --exp_name=nullspace_pick_v2 --wandb=null 2>&1 | tee -a "$OUT/train.log"
fi

for s in "$W"/run/step*; do
  n=$(basename "$s")
  case $n in *unsharded*) continue;; esac
  [ -f "$OUT/action_expert_$n.pt" ] || python "$W/ft/scripts/extract_action_expert.py" "$s" "$OUT/action_expert_$n.pt"
done
sha256sum "$OUT"/*.pt
touch "$OUT/DONE"
