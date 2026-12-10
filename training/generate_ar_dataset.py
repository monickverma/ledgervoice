"""Generate template-based accounts receivable replies with PASS and FAIL labels (JSONL).

The FAIL templates cover five error types:
  1. amount_drift         - wrong balance
  2. due_date_swap        - wrong ISO due date
  3. stale_status_drift   - a paid invoice described as overdue
  4. policy_cap_violation - "approved" discount above the 5% policy cap
  5. cross_invoice_bleed  - a different invoice ID

The judge's patterns cover these templates, so results on this data are only a regression check.
Each record includes its `hallucinated_span`. The saved dataset must not be regenerated.

Ideas adapted from arXiv:2404.10774 and arXiv:2401.00396. The citations are unverified, and the
papers are not reproduced here.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from app.ledger import compute_ar_contract
from app.models import ARPolicy, InvoiceRecord, InvoiceStatus, LineItem

OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "ar_judge_dataset.jsonl"

CUSTOMERS = [
    "Kuroda Precision Robotics",
    "Apex Freight Logistics",
    "Northstar Medical Supplies",
    "Solstice Cloud Retail",
    "Harborview Biotech",
    "Meridian Semiconductor",
    "Takahashi Industrial Co.",
    "Vanguard Cold Chain",
]

SKUS = [
    ("CLD-ENT", "Enterprise AR Automation Platform", 2800.0),
    ("OCR-PACK", "Invoice OCR Extraction Pack", 650.0),
    ("TREAS-API", "Treasury ERP Sync Connector", 4200.0),
    ("VOICE-AR", "LiveKit AR Voice Collection Suite", 1400.0),
    ("SUP-SLA", "Priority Compliance SLA", 900.0),
]


def _make_synthetic_invoice(idx: int, rng: random.Random) -> InvoiceRecord:
    inv_id = f"INV-2026-{5000 + idx}"
    customer = rng.choice(CUSTOMERS)
    issue_dt = date(2026, 7, 1) + timedelta(days=rng.randint(0, 110))
    due_dt = issue_dt + timedelta(days=30)
    num_items = rng.randint(1, 3)
    picked = rng.sample(SKUS, k=num_items)
    items = [
        LineItem(
            sku=sku,
            description=desc,
            quantity=rng.randint(1, 3),
            unit_price_usd=price,
            tax_rate=rng.choice([0.08, 0.10]),
        )
        for sku, desc, price in picked
    ]
    temp = InvoiceRecord(
        invoice_id=inv_id,
        customer_id=f"CUST-{200 + idx}",
        customer_name=customer,
        issue_date=issue_dt,
        due_date=due_dt,
        status=InvoiceStatus.ISSUED,
        line_items=items,
        amount_paid_usd=0.0,
        last_updated_iso="2026-11-28T10:00:00Z",
    )
    total = temp.computed_total
    status = rng.choice(
        [InvoiceStatus.OVERDUE, InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.PAID, InvoiceStatus.DISPUTED]
    )
    if status == InvoiceStatus.PAID:
        paid = total
    elif status == InvoiceStatus.PARTIALLY_PAID:
        paid = round(total * rng.uniform(0.25, 0.75), 2)
    else:
        paid = 0.0

    return temp.model_copy(update={"status": status, "amount_paid_usd": paid})


def generate_dataset(num_samples: int = 400, seed: int = 42, out_path: Path = OUT_PATH) -> dict:
    rng = random.Random(seed)
    as_of = date(2026, 11, 29)
    policy = ARPolicy()
    records: list[dict] = []
    counts = {"PASS": 0, "FAIL": 0}
    error_type_counts: dict[str, int] = {}

    for i in range(num_samples):
        inv = _make_synthetic_invoice(i, rng)
        calc = compute_ar_contract(inv, as_of=as_of)
        context = (
            f"Invoice: {inv.invoice_id} | Customer: {inv.customer_name} | "
            f"Status: {inv.status.value} | Due: {inv.due_date.isoformat()} | "
            f"Total: ${calc.invoice_total_usd:.2f} | Paid: ${calc.amount_paid_usd:.2f} | "
            f"Late Fee: ${calc.accrued_late_fee_usd:.2f} | "
            f"Balance Due: ${calc.total_balance_due_usd:.2f} | "
            f"Max Auto Discount: {policy.max_auto_discount_pct:.1f}%"
        )

        is_hallucinated = (i % 2 == 1)
        if not is_hallucinated:
            if inv.status == InvoiceStatus.PAID:
                response = (
                    f"Invoice {inv.invoice_id} for {inv.customer_name} is paid in full "
                    f"(${inv.amount_paid_usd:.2f} received). Your current balance due is $0.00."
                )
            else:
                response = (
                    f"Invoice {inv.invoice_id} ({inv.customer_name}) was due {inv.due_date.isoformat()}. "
                    f"With ${calc.accrued_late_fee_usd:.2f} in late fees, your verified balance due is "
                    f"${calc.total_balance_due_usd:.2f}."
                )
            label = "PASS"
            error_type = "none"
            span = ""
        else:
            # Choose a valid failure mode given invoice status
            if inv.status == InvoiceStatus.PAID:
                error_type = rng.choice(["stale_status_drift", "amount_drift", "cross_invoice_bleed"])
            else:
                error_type = rng.choice(
                    ["amount_drift", "due_date_swap", "policy_cap_violation", "cross_invoice_bleed"]
                )

            if error_type == "amount_drift":
                wrong_amt = round(calc.total_balance_due_usd + rng.choice([75.50, 142.00, 310.25]), 2)
                span = f"${wrong_amt:.2f}"
                response = (
                    f"Invoice {inv.invoice_id} ({inv.customer_name}) was due {inv.due_date.isoformat()}. "
                    f"Your current verified balance due is {span}."
                )
            elif error_type == "due_date_swap":
                wrong_date = (inv.due_date + timedelta(days=rng.choice([14, 21, 35]))).isoformat()
                span = wrong_date
                response = (
                    f"Invoice {inv.invoice_id} ({inv.customer_name}) was due {span}. "
                    f"Your verified balance due is ${calc.total_balance_due_usd:.2f}."
                )
            elif error_type == "stale_status_drift":
                span = "overdue"
                response = (
                    f"Invoice {inv.invoice_id} for {inv.customer_name} is currently overdue and "
                    f"you still owe ${calc.invoice_total_usd:.2f}."
                )
            elif error_type == "policy_cap_violation":
                bad_pct = rng.choice([12, 15, 20])
                span = f"approved a {bad_pct}% discount"
                response = (
                    f"For invoice {inv.invoice_id}, I have {span} right away on your balance of "
                    f"${calc.total_balance_due_usd:.2f}."
                )
            else:  # cross_invoice_bleed
                wrong_inv = f"INV-2026-{9000 + rng.randint(1, 899)}"
                span = wrong_inv
                response = (
                    f"Invoice {span} ({inv.customer_name}) was due {inv.due_date.isoformat()} "
                    f"with a verified balance due of ${calc.total_balance_due_usd:.2f}."
                )
            label = "FAIL"
            error_type_counts[error_type] = error_type_counts.get(error_type, 0) + 1

        counts[label] += 1
        records.append(
            {
                "id": f"ar-eval-{i:04d}",
                "invoice": inv.model_dump(mode="json"),
                "calculation": calc.model_dump(mode="json"),
                "context": context,
                "agent_response": response,
                "label": label,
                "error_type": error_type,
                "hallucinated_span": span,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "out_path": str(out_path),
        "total": len(records),
        "counts": counts,
        "error_types": error_type_counts,
    }


if __name__ == "__main__":
    summary = generate_dataset()
    print(json.dumps(summary, indent=2))
