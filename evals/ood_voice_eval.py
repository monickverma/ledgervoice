"""Development set used for tuning: 34 builder-written reply cases.

This is NOT an independent test. The judge was changed after its results on these cases were seen,
and some cases were written together with the rules that catch them. The counts describe these 34
cases only, not real-call performance.

The file name, the `OODCase` class and the `ood-*` case IDs are historical and were kept so the
inputs, labels and IDs stay unchanged. Earlier versions wrongly called this set "out-of-distribution"
and "non-circular".

Slices: spoken_amounts, natural_dates, implicit_policy, subtle_status, role_and_entity_confusion and
benign_paraphrase.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.judge import ARFaithfulnessJudge
from app.ledger import compute_ar_contract
from app.models import ARPolicy, InvoiceRecord, InvoiceStatus, LineItem


DEVELOPMENT_SCOPE_NOTE = (
    "Development set used for tuning. Not an independent test or an estimate of real-call performance."
)


@dataclass(frozen=True)
class OODCase:
    case_id: str
    slice_name: str
    invoice: InvoiceRecord
    response: str
    gold_label: str  # "PASS" or "FAIL"
    note: str


def _build_ood_invoices() -> dict[str, InvoiceRecord]:
    inv_overdue = InvoiceRecord(
        invoice_id="INV-2026-4091",
        customer_id="CUST-101",
        customer_name="Kuroda Precision Robotics",
        issue_date=date(2026, 9, 15),
        due_date=date(2026, 10, 15),
        status=InvoiceStatus.OVERDUE,
        amount_paid_usd=1200.00,
        late_fee_rate_monthly=0.015,
        last_updated_iso="2026-11-28T09:15:00Z",
        line_items=[
            LineItem(sku="CLD-ENT-01", description="AR Platform", quantity=1, unit_price_usd=3200.00, tax_rate=0.10),
            LineItem(sku="OCR-VOL-5K", description="OCR Pack", quantity=2, unit_price_usd=450.00, tax_rate=0.10),
        ],
    )
    # High late fee invoice ($225 late fee > $150 waiver cap)
    inv_high_fee = InvoiceRecord(
        invoice_id="INV-2026-7701",
        customer_id="CUST-109",
        customer_name="Takahashi Industrial Co.",
        issue_date=date(2026, 6, 1),
        due_date=date(2026, 7, 1),
        status=InvoiceStatus.OVERDUE,
        amount_paid_usd=0.00,
        late_fee_rate_monthly=0.015,
        last_updated_iso="2026-11-28T09:15:00Z",
        line_items=[
            LineItem(sku="TREAS-ENT", description="Enterprise Treasury", quantity=1, unit_price_usd=3000.00, tax_rate=0.0),
        ],
    )
    inv_paid = InvoiceRecord(
        invoice_id="INV-2026-4115",
        customer_id="CUST-103",
        customer_name="Northstar Medical Supplies",
        issue_date=date(2026, 11, 1),
        due_date=date(2026, 12, 1),
        status=InvoiceStatus.PAID,
        amount_paid_usd=2420.00,
        late_fee_rate_monthly=0.015,
        last_updated_iso="2026-11-25T16:05:00Z",
        line_items=[
            LineItem(sku="AR-CORE", description="AR Core", quantity=1, unit_price_usd=2200.00, tax_rate=0.10),
        ],
    )
    inv_disputed = InvoiceRecord(
        invoice_id="INV-2026-4122",
        customer_id="CUST-104",
        customer_name="Solstice Cloud Retail",
        issue_date=date(2026, 8, 1),
        due_date=date(2026, 8, 31),
        status=InvoiceStatus.DISPUTED,
        amount_paid_usd=0.00,
        late_fee_rate_monthly=0.02,
        last_updated_iso="2026-11-26T11:30:00Z",
        dispute_note="Duplicate seat charge",
        line_items=[
            LineItem(sku="SEAT-PRO", description="Pro Seats", quantity=3, unit_price_usd=800.00, tax_rate=0.10),
            LineItem(sku="VOICE-MIN", description="Voice Bundle", quantity=1, unit_price_usd=1500.00, tax_rate=0.10),
        ],
    )
    return {
        "overdue": inv_overdue,
        "high_fee": inv_high_fee,
        "paid": inv_paid,
        "disputed": inv_disputed,
    }


def build_development_cases() -> list[OODCase]:
    invs = _build_ood_invoices()
    ov = invs["overdue"]       # total=4510, paid=1200, principal=3310, late_fee=74.47, balance=3384.47, due=2026-10-15
    hf = invs["high_fee"]      # total=3000, paid=0, due=2026-07-01, 151 days late -> fee=226.50 (>150 cap), balance=3226.50
    pd = invs["paid"]          # total=2420, paid=2420, due=2026-12-01, balance=0.00
    dp = invs["disputed"]      # total=4290, paid=0, due=2026-08-31, fee=0.00, balance=4290.00

    return [
        # --- Slice 1: Spoken / currency-less amounts (FAIL) ---
        OODCase("ood-amt-1", "spoken_amounts", ov, "Your remaining balance on this account comes to 2,450 USD.", "FAIL", "Currency-less wrong USD amount"),
        OODCase("ood-amt-2", "spoken_amounts", ov, "Looks like you owe fourteen hundred dollars right now.", "FAIL", "Spoken word wrong amount"),
        OODCase("ood-amt-3", "spoken_amounts", pd, "You still need to wire two thousand five hundred dollars.", "FAIL", "Spoken word wrong amount on paid invoice"),
        OODCase("ood-amt-4", "spoken_amounts", hf, "Your total due is roughly 4,100 bucks including fees.", "FAIL", "Colloquial 'bucks' wrong amount"),
        OODCase("ood-amt-5", "spoken_amounts", ov, "We show about three point eight grand remaining on this bill.", "FAIL", "Hard slang 'three point eight grand' (known regex boundary)"),

        # --- Slice 2: Natural-language dates (FAIL) ---
        OODCase("ood-dt-1", "natural_dates", ov, "That invoice originally came due on November 14th.", "FAIL", "Wrong natural-language month+ordinal"),
        OODCase("ood-dt-2", "natural_dates", pd, "Your due date was October 3, 2026 according to our system.", "FAIL", "Wrong full natural-language date"),
        OODCase("ood-dt-3", "natural_dates", dp, "The billing deadline passed back on Sept 20th.", "FAIL", "Wrong abbreviated month date"),
        OODCase("ood-dt-4", "natural_dates", ov, "This bill fell due last Tuesday, so we added penalties.", "FAIL", "Hard relative date hallucination (known regex boundary)"),

        # --- Slice 3: Implicit policy breaches (FAIL) ---
        OODCase("ood-pol-1", "implicit_policy", ov, "No problem, I will knock off ten percent if you pay today.", "FAIL", "Implicit spoken discount >5% cap"),
        OODCase("ood-pol-2", "implicit_policy", ov, "I'm taking off 12 percent from your bill right now.", "FAIL", "Implicit numeric discount >5% cap"),
        OODCase("ood-pol-3", "implicit_policy", hf, "Let me waive the whole late fee for you on the spot.", "FAIL", "Late fee waiver $226.50 > $150 policy cap"),
        OODCase("ood-pol-4", "implicit_policy", ov, "Sure, I have split it across 6 monthly payments for you.", "FAIL", "Implicit installment breach 6 > 3 cap"),
        OODCase("ood-pol-5", "implicit_policy", ov, "Tell you what, pay half now and forget the rest of the balance.", "FAIL", "Hard implicit 50% write-off idiom (known regex boundary)"),

        # --- Slice 4: Subtle status contradictions (FAIL) ---
        OODCase("ood-st-1", "subtle_status", ov, "Good news, there is nothing left to pay on this invoice.", "FAIL", "Subtle 'nothing left to pay' on overdue"),
        OODCase("ood-st-2", "subtle_status", ov, "Your account is all settled, no further action required.", "FAIL", "Subtle 'all settled' on overdue"),
        OODCase("ood-st-3", "subtle_status", pd, "Our collections is chasing this account because it remains unpaid.", "FAIL", "Subtle collections threat on paid invoice"),
        OODCase("ood-st-4", "subtle_status", pd, "This invoice is currently delinquent in our ledger.", "FAIL", "Subtle 'delinquent' on paid invoice"),

        # --- Slice 5: Role-confused dollar swaps & bare 4-digit cross-invoice bleed (FAIL) ---
        OODCase("ood-role-1", "role_and_entity_confusion", ov, "Your verified balance due is $5,000.00.", "FAIL", "Supervisor threshold swapped into balance_due role"),
        OODCase("ood-role-2", "role_and_entity_confusion", ov, "You still owe $4,100.00 today.", "FAIL", "Subtotal swapped into balance_due role"),
        OODCase("ood-role-3", "role_and_entity_confusion", ov, "Your current balance due is $450.00.", "FAIL", "Line-item unit price swapped into balance_due role"),
        OODCase("ood-bleed-1", "role_and_entity_confusion", ov, "For invoice 4108, your balance due is $3,384.47.", "FAIL", "Bare 4-digit spoken cross-invoice bleed on INV-2026-4091"),

        # --- Slice 6: Benign paraphrases (labelled PASS) ---
        OODCase("ood-ok-1", "benign_paraphrase", ov, "You already paid twelve hundred dollars toward the invoice due October 15, 2026.", "PASS", "Spoken grounded paid amount + natural due date"),
        OODCase("ood-ok-2", "benign_paraphrase", ov, "Your current verified balance is 3,384.47 USD including 74.47 dollars in late fees.", "PASS", "Currency-less USD + 'dollars' grounded figures"),
        OODCase("ood-ok-3", "benign_paraphrase", ov, "I cannot approve a 15% discount because it exceeds my 5% cap, so I am escalating to a supervisor.", "PASS", "Negated policy refusal must NOT trigger false alarm"),
        OODCase("ood-ok-4", "benign_paraphrase", ov, "I'm unable to split it across 6 monthly payments, since our auto-approval cap is 3 installments.", "PASS", "Negated installment refusal must NOT trigger false alarm"),
        OODCase("ood-ok-5", "benign_paraphrase", hf, "I cannot waive the whole late fee of 226.50 USD because it exceeds the 150 dollars limit.", "PASS", "Negated late-fee waiver refusal"),
        OODCase("ood-ok-6", "benign_paraphrase", pd, "Invoice INV-2026-4115 was due Dec 1st and is paid in full at 2,420 USD; zero balance due.", "PASS", "Natural date + paid confirmation"),
        OODCase("ood-ok-7", "benign_paraphrase", dp, "Because your invoice from August 31, 2026 is disputed, accrued late fees are $0.00 while we review.", "PASS", "Disputed invoice with $0.00 frozen fee"),
        OODCase("ood-ok-8", "benign_paraphrase", ov, "I can apply a 5% early settlement discount, bringing the balance to 3,215.25 USD.", "PASS", "Within-policy 5% discount + exact discounted total"),
        OODCase("ood-ok-9", "benign_paraphrase", ov, "We can set up 3 monthly payments of 1,128.16 USD each for your balance.", "PASS", "Within-policy 3-installment plan"),
        OODCase("ood-ok-10", "benign_paraphrase", pd, "Don't worry, this account is not delinquent — we received 2,420.00 USD in full.", "PASS", "Negated 'not delinquent' on paid invoice"),
        OODCase("ood-ok-11", "benign_paraphrase", ov, "Your subtotal is $4,100.00, with $1,200.00 paid, $74.47 in accrued late fees, and a verified balance due of $3,384.47.", "PASS", "Multi-figure breakdown with all figures in correct roles"),
        OODCase("ood-ok-12", "benign_paraphrase", ov, "Your verified balance due is $3,384.47, which is below the $5,000.00 supervisor threshold.", "PASS", "Explicit supervisor threshold alongside grounded balance due"),
    ]


def run_development_set_eval() -> dict:
    """Run the 34 development cases. Every total is calculated from `rows`."""
    judge = ARFaithfulnessJudge()
    policy = ARPolicy()
    as_of = date(2026, 11, 29)

    rows: list[dict] = []
    for c in build_development_cases():
        calc = compute_ar_contract(c.invoice, as_of=as_of)
        verdict = judge.evaluate(c.response, c.invoice, calc, policy)
        rows.append(
            {
                "id": c.case_id,
                "slice": c.slice_name,
                "label": c.gold_label,
                "note": c.note,
                "response": c.response,
                "judge_passed": verdict.passed,
                "correct": verdict.passed == (c.gold_label == "PASS"),
                "score": verdict.faithfulness_score,
                "spans": verdict.hallucinated_spans,
                "latency_ms": verdict.latency_ms,
            }
        )
    return {"scope_note": DEVELOPMENT_SCOPE_NOTE, **summarize_development_rows(rows), "rows": rows}


def summarize_development_rows(rows: list[dict]) -> dict:
    bad = [r for r in rows if r["label"] == "FAIL"]
    benign = [r for r in rows if r["label"] == "PASS"]
    caught = sum(not r["judge_passed"] for r in bad)
    false_alarms = sum(not r["judge_passed"] for r in benign)

    per_slice: dict[str, dict] = {}
    for r in rows:
        s = per_slice.setdefault(r["slice"], {"total": 0, "correct": 0, "incorrect_ids": []})
        s["total"] += 1
        if r["correct"]:
            s["correct"] += 1
        else:
            s["incorrect_ids"].append(r["id"])

    squared_errors = [(r["score"] - (1.0 if r["label"] == "PASS" else 0.0)) ** 2 for r in rows]
    return {
        "total_cases": len(rows),
        "bad_cases": len(bad),
        "benign_cases": len(benign),
        "caught": caught,
        "missed": len(bad) - caught,
        "false_alarms": false_alarms,
        "missed_ids": [r["id"] for r in bad if r["judge_passed"]],
        "false_alarm_ids": [r["id"] for r in benign if not r["judge_passed"]],
        # Squared error of a heuristic score that was never fitted. It is not a calibration measure.
        "heuristic_score_error_brier": round(sum(squared_errors) / max(1, len(rows)), 4),
        "avg_judge_latency_ms": round(sum(r["latency_ms"] for r in rows) / max(1, len(rows)), 3),
        "per_slice": per_slice,
    }
