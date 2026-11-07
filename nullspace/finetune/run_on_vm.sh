#!/usr/bin/env bash
# Run the open and close fine-tune of MolmoBot-DROID on a Linux GPU machine. It does what finetune_colab.ipynb does.
#
# Usage: run_on_vm.sh <work dir that holds nullspace_ft.tar> [max steps]
# The script writes <work dir>/out/action_expert_step*.pt and <work dir>/out/train.log. It can run again after a
# failure: it skips the steps that are done.
set -euo pipefail
W=$(readlink -f "$1")
STEPS=${2:-3000}
OUT=$W/out
mkdir -p "$OUT"
cd "$W"

[ -d ft ] || { mkdir -p ft && tar --warning=no-unknown-keyword -xf nullspace_ft.tar -C ft; }
[ -d MolmoBot ] || git clone -q https://github.com/allenai/MolmoBot.git MolmoBot
git -C MolmoBot checkout -q 33c0ca7

# MolmoBot needs Python 3.11.
command -v uv > /dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh; }
export PATH=$HOME/.local/bin:$PATH
[ -x venv/bin/python ] || uv venv -q -p 3.11 venv
export VIRTUAL_ENV=$W/venv PATH=$W/venv/bin:$PATH
uv pip install -q -e "MolmoBot/MolmoBot[train]" "omegaconf==2.3.0" decord zstandard datasets "huggingface_hub[cli]"
# The newest torch wheel needs a newer driver than the Nebius CUDA 12 image has.
uv pip install -q torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name())"

# MolmoBot-DROID at the revision that the policy image serves.
[ -f ckpt/model.pt ] || hf download allenai/MolmoBot-DROID config.yaml model.pt \
    --revision cbe6ec358958d07ddfb20d3aa54e560e9e1b18c9 --local-dir ckpt > /dev/null
# One train shard of pick and one of pick-and-place, to keep those skills.
M=$W/mbdata
if [ ! -f "$M/.done" ]; then
  hf download allenai/molmobot-data bulk_download.py --repo-type dataset --local-dir "$W" > /dev/null
  for c in FrankaPickOmniCamConfig FrankaPickAndPlaceOmniCamConfig; do
    python bulk_download.py --config $c --part 0 --max_part_shards 1 --split train --yes "$M"
  done
  python ft/scripts/prep_train_set.py ckpt/config.yaml ft/stats.yaml \
      "$M/FrankaPickOmniCamConfig/part0" "$M/FrankaPickAndPlaceOmniCamConfig/part0"
  touch "$M/.done"
fi

D=$W/ft/demos
cd MolmoBot/MolmoBot
if ! ls "$W/run" 2>/dev/null | grep -q "step$STEPS$"; then
  torchrun --nproc_per_node=1 "$W/ft/scripts/train.py" "$W/ckpt" \
    --data_paths $D/open_20261105 $D/close_a_20261105 $D/close_b_20261105 \
        $M/FrankaPickOmniCamConfig/part0 $M/FrankaPickAndPlaceOmniCamConfig/part0 \
    --dataset_sample_rates 0.25 0.125 0.125 0.25 0.25 \
    --val_data_paths $D/open_20261105 $D/close_a_20261105 --val_interval 500 --val_max_examples 256 \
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
    --data.packing=null --optimizer.action_expert_learning_rate=5e-5 \
    --max_duration=$STEPS --save_interval=1000 --save_num_checkpoints_to_keep=3 \
    --save_folder="$W/run" --exp_name=nullspace_openclose --wandb=null 2>&1 | tee -a "$OUT/train.log"
fi

for s in "$W"/run/step*; do
  n=$(basename "$s")
  case $n in *unsharded*) continue;; esac
  [ -f "$OUT/action_expert_$n.pt" ] || python "$W/ft/scripts/extract_action_expert.py" "$s" "$OUT/action_expert_$n.pt"
done
ls -la "$OUT"
