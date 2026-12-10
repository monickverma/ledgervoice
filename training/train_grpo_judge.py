"""GRPO training script for a small judge model (Unsloth QLoRA and TRL). NEVER RUN.

There is no trained model, checkpoint or result. Model training needs a CUDA GPU, and the memory
it needs has not been measured. Tests cover only the three reward functions, on fixed strings:
  1. json_schema_reward       - valid JSON with the required keys
  2. verdict_accuracy_reward  - PASS / FAIL matches the label
  3. span_recall_reward       - the error span matches when the label is FAIL

Ideas adapted from arXiv:2608.30005, arXiv:2607.05391 and arXiv:2310.17631. The citations are
unverified, and the papers are not reproduced here.

Usage (with `pip install '.[training]'`):
    python training/train_grpo_judge.py --dataset data/ar_judge_dataset.jsonl --output_dir checkpoints/qwen3-4b-ar-judge
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

SYSTEM_PROMPT = (
    "You are a strict Accounts Receivable (AR) Financial Faithfulness Judge. "
    "Given GROUNDED LEDGER CONTEXT and an AGENT VOICE RESPONSE, verify every dollar amount, "
    "ISO date, invoice ID, payment status, and policy cap. "
    "Respond ONLY with valid JSON: "
    '{"verdict": "PASS"|"FAIL", "faithfulness_score": 0.0..1.0, "error_span": "...", "rationale": "..."}'
)


def parse_judge_json(text: str) -> dict | None:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
        if isinstance(obj, dict) and {"verdict", "faithfulness_score", "error_span", "rationale"} <= set(obj.keys()):
            return obj
    except json.JSONDecodeError:
        return None
    return None


def json_schema_reward(completions, **kwargs) -> list[float]:
    rewards = []
    for comp in completions:
        text = comp[0]["content"] if isinstance(comp, list) else str(comp)
        parsed = parse_judge_json(text)
        rewards.append(1.0 if parsed is not None else -1.0)
    return rewards


def verdict_accuracy_reward(completions, label, **kwargs) -> list[float]:
    rewards = []
    for comp, gold in zip(completions, label):
        text = comp[0]["content"] if isinstance(comp, list) else str(comp)
        parsed = parse_judge_json(text)
        if not parsed:
            rewards.append(-1.0)
            continue
        pred = str(parsed.get("verdict", "")).strip().upper()
        rewards.append(2.0 if pred == gold else -1.5)
    return rewards


def span_recall_reward(completions, label, hallucinated_span, **kwargs) -> list[float]:
    rewards = []
    for comp, gold, gold_span in zip(completions, label, hallucinated_span):
        text = comp[0]["content"] if isinstance(comp, list) else str(comp)
        parsed = parse_judge_json(text)
        if not parsed:
            rewards.append(0.0)
            continue
        pred_span = str(parsed.get("error_span", "")).strip().lower()
        if gold == "PASS":
            rewards.append(0.5 if pred_span in ("", "none", "null") else -0.5)
        else:
            rewards.append(1.0 if gold_span and gold_span.lower() in pred_span else 0.0)
    return rewards


def load_grpo_rows(dataset_path: Path) -> list[dict]:
    rows = []
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            rows.append(
                {
                    "prompt": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {
                            "role": "user",
                            "content": (
                                f"GROUNDED LEDGER CONTEXT:\n{rec['context']}\n\n"
                                f"AGENT VOICE RESPONSE:\n{rec['agent_response']}"
                            ),
                        },
                    ],
                    "label": rec["label"],
                    "hallucinated_span": rec["hallucinated_span"],
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="GRPO training for a small judge model (never run)")
    parser.add_argument("--model_name", default="unsloth/Qwen3-4B-Base")
    parser.add_argument("--dataset", type=Path, default=Path("data/ar_judge_dataset.jsonl"))
    parser.add_argument("--output_dir", type=Path, default=Path("checkpoints/qwen3-4b-ar-judge"))
    parser.add_argument("--max_steps", type=int, default=300)
    parser.add_argument("--num_generations", type=int, default=4)
    parser.add_argument("--learning_rate", type=float, default=5e-6)
    args = parser.parse_args()

    from datasets import Dataset
    from trl import GRPOConfig, GRPOTrainer
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.model_name,
        max_seq_length=2048,
        load_in_4bit=True,
        fast_inference=True,
        gpu_memory_utilization=0.7,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        lora_alpha=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    dataset = Dataset.from_list(load_grpo_rows(args.dataset))
    config = GRPOConfig(
        output_dir=str(args.output_dir),
        learning_rate=args.learning_rate,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        num_generations=args.num_generations,
        max_prompt_length=768,
        max_completion_length=256,
        max_steps=args.max_steps,
        logging_steps=10,
        save_steps=100,
        report_to="none",
    )

    trainer = GRPOTrainer(
        model=model,
        processing_class=tokenizer,
        reward_funcs=[json_schema_reward, verdict_accuracy_reward, span_recall_reward],
        args=config,
        train_dataset=dataset,
    )
    trainer.train()
    model.save_pretrained(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))


if __name__ == "__main__":
    main()
