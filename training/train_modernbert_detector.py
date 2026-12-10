"""Training script for a ModernBERT reply classifier. NEVER RUN.

There is no trained model, checkpoint or result, and no speed has been measured. The script would
train a whole-reply (sequence-level) classifier on `data/ar_judge_dataset.jsonl`. It does not label
error spans, and the LiveKit worker does not use it.

Idea adapted from arXiv:2502.17125. The citation is unverified, and the paper is not reproduced here.

Usage (with `pip install '.[training]'`):
    python training/train_modernbert_detector.py --dataset data/ar_judge_dataset.jsonl --output_dir checkpoints/modernbert-ar-guard
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_classification_rows(dataset_path: Path) -> list[dict]:
    rows = []
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            rows.append(
                {
                    "text": f"CONTEXT: {rec['context']} [SEP] RESPONSE: {rec['agent_response']}",
                    "label": 0 if rec["label"] == "PASS" else 1,  # 1 = hallucinated
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="ModernBERT reply classifier training (never run)")
    parser.add_argument("--model_name", default="unsloth/ModernBERT-base")
    parser.add_argument("--dataset", type=Path, default=Path("data/ar_judge_dataset.jsonl"))
    parser.add_argument("--output_dir", type=Path, default=Path("checkpoints/modernbert-ar-guard"))
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--batch_size", type=int, default=16)
    parser.add_argument("--learning_rate", type=float, default=3e-5)
    args = parser.parse_args()

    from datasets import Dataset
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        Trainer,
        TrainingArguments,
    )

    rows = load_classification_rows(args.dataset)
    split_idx = int(len(rows) * 0.85)
    train_ds = Dataset.from_list(rows[:split_idx])
    eval_ds = Dataset.from_list(rows[split_idx:])

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)

    def tokenize(batch):
        return tokenizer(batch["text"], truncation=True, max_length=1024, padding="max_length")

    train_tok = train_ds.map(tokenize, batched=True)
    eval_tok = eval_ds.map(tokenize, batched=True)

    model = AutoModelForSequenceClassification.from_pretrained(
        args.model_name,
        num_labels=2,
        id2label={0: "GROUNDED", 1: "HALLUCINATED"},
        label2id={"GROUNDED": 0, "HALLUCINATED": 1},
    )

    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        logging_steps=10,
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_tok,
        eval_dataset=eval_tok,
        processing_class=tokenizer,
    )
    trainer.train()
    trainer.save_model(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))


if __name__ == "__main__":
    main()
