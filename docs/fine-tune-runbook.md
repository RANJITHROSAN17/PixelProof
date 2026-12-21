# Fine-tune runbook — Nemotron-style review models on Nebius preemptible GPU VMs

Goal: cheaply fine-tune an open vision-language model on
**evidence-grounded review pairs** (ProofBench data) and measure it back
against the published protocol ([`docs/proofbench.md`](proofbench.md)).

Everything here runs on a **preemptible** Nebius AI Cloud VM: reviews and
training jobs are fault-tolerant (checkpoint + resume), so preemptible
pricing is the right trade. Current Token Factory per-token prices are
printed in [`docs/nebius-usage.md`](nebius-usage.md); AI Cloud VM prices
are whatever the console shows when you launch — check
`nebius.com/console` rather than trusting a number in a doc.

## 0. What you need

- Nebius AI Cloud account with credits (hackathon grants $25 — see
  `docs/nebius-usage.md`).
- A GPU VM (L40S/H100 class — pick what the console lists as
  preemptible; 1× GPU is enough for LoRA).
- This repo cloned on the VM.

## 1. Launch the preemptible VM

```bash
# in the Nebius console: AI Cloud → Instances → Create instance
#   image: PyTorch (or Ubuntu 22.04 + CUDA driver)
#   GPU:   1× L40S or H100, PREEMPTIBLE/spot billing
#   disk:  ≥100 GB (checkpoints + datasets)
ssh -i <your-key> ubuntu@<vm-ip>
```

Preemption discipline (the whole reason this is cheap):

- save checkpoints often (`save_steps: 50` below),
- keep the dataset + training config in git or object storage, not only
  on the VM disk,
- on a preemption notice or a dead SSH session: re-run the same command
  with `--resume_from_checkpoint latest` (step 4) — nothing is lost.

## 2. Toolchain

```bash
git clone https://github.com/hiyouga/LLaMA-Factory && cd LLaMA-Factory
uv venv && uv pip install -e ".[torch,metrics]"   # or: pip install -e .
uv pip install pillow                              # for our exporter
```

LLaMA-Factory is referenced, not vendored — pin a release tag your team
has verified before a long run.

## 3. Data prep — ProofBench → SFT JSONL

From this repo, on the VM:

```bash
python eval/gen_fixtures.py          # rebuild the 5 labelled cases
python eval/export_sft.py --out data/proofbench_sft.jsonl
```

`eval/export_sft.py` converts each case into one supervised sample:
the BASE/HEAD image pair + a target that states the measured evidence
and the correct verdict (from `expected.json`). It is deliberately
small — the format is the point:

```json
{"messages": [
  {"role": "system", "content": "You are a visual regression reviewer. Answer with JSON containing a visual_regressions array."},
  {"role": "user",   "content": "BASE and HEAD screenshots of a mobile app header. Measurement: 3.308% pixels changed. Is there a real visual regression? Respond with JSON."},
  {"role": "assistant", "content": "{\"visual_regressions\":[{\"description\":\"nav renders on top of the logo\",\"confidence\":0.97}]}"}
],
 "images": ["eval/cases/nav_overlap/base.png", "eval/cases/nav_overlap/head.png"]}
```

For the real experiment, append your harvested cases (proofbench.md §
Extension plan) — the exporter takes any directory in the same layout
as `eval/cases/`.

## 4. LoRA training (resumable)

```bash
llamafactory-cli train \
  --model_name_or_path Qwen/Qwen2.5-VL-7B-Instruct \
  --stage sft \
  --do_train \
  --dataset proofbench_sft \
  --hf_dataset_json_file data/proofbench_sft.jsonl \
  --lora_target all \
  --lora_rank 16 \
  --learning_rate 1e-4 \
  --num_train_epochs 3 \
  --per_device_train_batch_size 1 \
  --gradient_accumulation_steps 8 \
  --save_steps 50 \
  --save_total_limit 3 \
  --logging_steps 5 \
  --bf16 true \
  --output_dir out/proofbench-lora
```

After a preemption, add:

```bash
  --resume_from_checkpoint out/proofbench-lora/latest_checkpoint
```

Model choice is a knob, not a religion: any VL instruct model that fits
the GPU works — the benchmark does not care which checkpoint produced
the verdicts, only whether they are right.

## 5. Evaluate against ProofBench (the whole point)

ProofBench's model stage speaks plain OpenAI-compatible chat — serve
the merged LoRA locally and point the eval at it:

```bash
# merge LoRA into the base model, serve with vLLM (OpenAI-compatible)
vllm serve out/proofbench-lora-merged --port 8000

# eval/run.py --model reads these — no code changes:
NEBIUS_BASE_URL=http://127.0.0.1:8000/v1 \
NEBIUS_MODEL=out/proofbench-lora-merged \
NEBIUS_API_KEY=local \
python eval/run.py --model
```

Success criteria (decide before you train, write the numbers down):

1. **No regression** on the measure stage (it is code, not a model —
   must stay 100%/100% on the current cases).
2. Model-stage precision/recall on the held-out cases **≥ the base
   model's** numbers from the same run (print both usage lines).
3. Cost accounting: GPU-seconds on the preemptible VM + tokens, versus
   the Token Factory cost of the same eval — reported honestly in both
   units.

## 6. What "done" looks like

- `data/proofbench_sft.jsonl` + training config committed (or
  referenced by commit hash),
- checkpoint(s) in object storage,
- a table in the PR description: base model vs fine-tuned, precision /
  recall / accuracy from `eval/run.py --model`, both usage lines,
- findings folded back into [`docs/proofbench.md`](proofbench.md).

## References

- Published protocol: [`docs/proofbench.md`](proofbench.md)
- Nebius products + Token Factory pricing: [`docs/nebius-usage.md`](nebius-usage.md)
- Remote-executor design (same VM shape, `PROOF_SSH_*`):
  [`docs/architecture.md`](architecture.md#phase-2-remote-executor-on-nebius-ai-cloud)
