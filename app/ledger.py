"""SQLite AR ledger, ID-only invoice lookup and deterministic invoice math.

1. Invoice lookup: one resolver loads a whole invoice record only when every ID in the request
   points to the same invoice. Otherwise the caller is asked to repeat the ID. Names are never
   used, and there is no authentication: a valid ID opens its record.
2. Freshness: cached records are used only if `last_updated_iso` still matches SQLite.
3. Deterministic arithmetic: subtotals, taxes, aging buckets, late fees and cross-footing checks
   are computed in Python, with no language model.

Ideas adapted from arXiv:2603.26815 and arXiv:2605.05409. The citations are unverified, and
neither paper is reproduced here.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from app.models import CalculationContract, InvoiceRecord, InvoiceStatus, LineItem

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "ar_ledger.db"


SEED_INVOICES: list[dict] = [
    {
        "invoice_id": "INV-2026-4091",
        "customer_id": "CUST-101",
        "customer_name": "Kuroda Precision Robotics",
        "issue_date": "2026-09-15",
        "due_date": "2026-10-15",
        "status": "overdue",
        "currency": "USD",
        "amount_paid_usd": 1200.00,
        "late_fee_rate_monthly": 0.015,
        "last_updated_iso": "2026-11-28T09:15:00Z",
        "dispute_note": None,
        "line_items": [
            {"sku": "CLD-ENT-01", "description": "Enterprise AR Automation Platform (Q3)", "quantity": 1, "unit_price_usd": 3200.00, "tax_rate": 0.10},
            {"sku": "OCR-VOL-5K", "description": "Invoice OCR Processing Pack (5,000 docs)", "quantity": 2, "unit_price_usd": 450.00, "tax_rate": 0.10},
        ],
    },
    {
        "invoice_id": "INV-2026-4108",
        "customer_id": "CUST-102",
        "customer_name": "Apex Freight Logistics",
        "issue_date": "2026-10-20",
        "due_date": "2026-11-19",
        "status": "partially_paid",
        "currency": "USD",
        "amount_paid_usd": 4000.00,
        "late_fee_rate_monthly": 0.015,
        "last_updated_iso": "2026-11-27T14:40:00Z",
        "dispute_note": "Customer requested verification of customs surcharge line item.",
        "line_items": [
            {"sku": "TREAS-API", "description": "Treasury Sync & ERP Connector", "quantity": 1, "unit_price_usd": 5500.00, "tax_rate": 0.08},
            {"sku": "SUP-PRI", "description": "Priority SLA Support Tier", "quantity": 1, "unit_price_usd": 1000.00, "tax_rate": 0.08},
        ],
    },
    {
        "invoice_id": "INV-2026-4115",
        "customer_id": "CUST-103",
        "customer_name": "Northstar Medical Supplies",
        "issue_date": "2026-11-01",
        "due_date": "2026-12-01",
        "status": "paid",
        "currency": "USD",
        "amount_paid_usd": 2420.00,
        "late_fee_rate_monthly": 0.015,
        "last_updated_iso": "2026-11-25T16:05:00Z",
        "dispute_note": None,
        "line_items": [
            {"sku": "AR-CORE", "description": "Peakflo AR Follow-up Core", "quantity": 1, "unit_price_usd": 2200.00, "tax_rate": 0.10},
        ],
    },
    {
        "invoice_id": "INV-2026-4122",
        "customer_id": "CUST-104",
        "customer_name": "Solstice Cloud Retail",
        "issue_date": "2026-08-01",
        "due_date": "2026-08-31",
        "status": "disputed",
        "currency": "USD",
        "amount_paid_usd": 0.00,
        "late_fee_rate_monthly": 0.02,
        "last_updated_iso": "2026-11-26T11:30:00Z",
        "dispute_note": "Disputing duplicate onboarding seat charge (qty 3 vs qty 2).",
        "line_items": [
            {"sku": "SEAT-PRO", "description": "Finance Ops Pro Seats", "quantity": 3, "unit_price_usd": 800.00, "tax_rate": 0.10},
            {"sku": "VOICE-MIN", "description": "LiveKit AR Voice Collection Bundle", "quantity": 1, "unit_price_usd": 1500.00, "tax_rate": 0.10},
        ],
    },
]


# --- Invoice ID references -------------------------------------------------------------------
# An ID followed directly by another number, or joined to more text, is malformed (fail closed).
_ID_SEP = r"(?:\s*-\s*|\s*)"
_ID_END = r"(?!\w)(?![-_/\\.:#]\w)(?!\s*[-–—_/\\]\s*[0-9])(?!\s+[0-9])"
_ID_END_RE = re.compile(_ID_END)
_FULL_ID_RE = re.compile(
    rf"(?<![\w-])INV{_ID_SEP}([0-9]{{4}}){_ID_SEP}([0-9]{{4}}){_ID_END}", re.IGNORECASE
)
_STRUCTURED_ID_RE = re.compile(rf"INV{_ID_SEP}([0-9]{{4}}){_ID_SEP}([0-9]{{4}})", re.IGNORECASE)
_IS = r"\s*(?:is|was)(?![A-Za-z_])"
_CUE_CONNECTOR = rf"(?:\s*(?:numbers?|num|nos?|ids?|ending(?:\s+in)?)(?![A-Za-z_])\.?(?:{_IS})?)?"
# `bare` is 'invoice is 4115', with no ID word. It can also be an amount, so it needs four leading
# digits and a money check. It doesn't match '#', so '#4115' stays a cue of its own.
_CUED_NUMBER_RE = re.compile(
    rf"(?:(?<!\w)(?:invoices?|bills?|accounts?)(?![A-Za-z_]){_CUE_CONNECTOR}[\s:#-]*"
    rf"|(?<!\w)inv(?=[\s#]){_CUE_CONNECTOR}[\s:#]*"
    r"|#\s*)(?P<cued>[0-9]\w*)"
    rf"|(?<!\w)(?:invoices?|bills?|accounts?)(?![A-Za-z_]){_IS}[\s:-]*(?P<bare>[0-9]{{4}}\w*)",
    re.IGNORECASE,
)
_LIST_WORD = r"(?:and|or|plus|as\s+well\s+as)\b"
_LISTED_NUMBER_RE = re.compile(
    rf"\s*(?:,\s*(?:{_LIST_WORD})?|{_LIST_WORD}|&|\+)\s*#?\s*([0-9]\w*)", re.IGNORECASE
)
_MONEY_OR_PERCENT_RE = re.compile(
    r"[.,][0-9]|\s*(?:%|per\s?cent\b|dollars?\b|usd\b|bucks\b)", re.IGNORECASE
)
_INV_LIKE_RE = re.compile(r"inv(?![A-Za-z])|inv\w*[-_][0-9]", re.IGNORECASE)
_MASK = "\x00"


@dataclass(frozen=True)
class InvoiceIdResolution:
    """Lookup result. `reason` is for code and tests only, never for replies, traces or audit data."""

    invoice_id: str | None
    reason: Literal["matched", "no_id", "malformed", "unknown", "ambiguous", "conflicting"]


def _classify_number(text: str, token: str, end: int) -> Literal["suffix", "ignore", "malformed"]:
    """Classify a number that follows an invoice cue. Short numbers ('bill 5 days late') are ignored."""
    complete = _ID_END_RE.match(text, end) is not None
    if complete and re.fullmatch(r"[0-9]{4}", token):
        return "suffix"
    if complete and re.fullmatch(r"[0-9]{1,2}(?:st|nd|rd|th)?", token, re.IGNORECASE):
        return "ignore"
    return "malformed"


def _collect_id_references(
    utterance: str, explicit_invoice_id: str | None
) -> tuple[list[tuple[str, str]], bool]:
    """Return every ('full' | 'suffix', value) reference, and whether any ID-like text is malformed."""
    refs: list[tuple[str, str]] = []
    malformed = False

    if explicit_invoice_id and explicit_invoice_id.strip():
        m = _STRUCTURED_ID_RE.fullmatch(explicit_invoice_id.strip())
        if m:
            refs.append(("full", f"INV-{m.group(1)}-{m.group(2)}"))
        else:
            malformed = True

    def add_listed_numbers(pos: int) -> int:
        """Read 'invoice 4091 and 4115' as two references. Returns the end of the list."""
        nonlocal malformed
        while (item := _LISTED_NUMBER_RE.match(utterance, pos)) is not None:
            if _MONEY_OR_PERCENT_RE.match(utterance, item.end()):
                break
            kind = _classify_number(utterance, item.group(1), item.end())
            if kind == "ignore":
                break
            if kind == "suffix":
                refs.append(("suffix", item.group(1)))
            else:
                malformed = True
            pos = item.end()
        return pos

    # Mask each reference once it is read, so its digits can't be read again as another one.
    masked = list(utterance)

    def mask(start: int, end: int) -> None:
        masked[start:end] = _MASK * (end - start)

    for m in _FULL_ID_RE.finditer(utterance):
        refs.append(("full", f"INV-{m.group(1)}-{m.group(2)}"))
        mask(m.start(), add_listed_numbers(m.end()))

    for m in _CUED_NUMBER_RE.finditer("".join(masked)):
        if m["bare"] and _MONEY_OR_PERCENT_RE.match(utterance, m.end()):
            continue
        token = m["cued"] or m["bare"]
        kind = _classify_number(utterance, token, m.end())
        if kind == "ignore":
            continue
        if kind == "suffix":
            refs.append(("suffix", token))
        else:
            malformed = True
        mask(m.start(), add_listed_numbers(m.end()))

    if _INV_LIKE_RE.search("".join(masked)):
        malformed = True
    return refs, malformed


class ARLedger:
    """SQLite-backed accounts receivable ledger with ID-only, fail-closed invoice lookup."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invoices (
                    invoice_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    customer_name TEXT NOT NULL,
                    issue_date TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    amount_paid_usd REAL NOT NULL,
                    late_fee_rate_monthly REAL NOT NULL,
                    last_updated_iso TEXT NOT NULL,
                    dispute_note TEXT,
                    line_items_json TEXT NOT NULL
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
            if count == 0:
                for inv in SEED_INVOICES:
                    conn.execute(
                        """
                        INSERT INTO invoices (
                            invoice_id, customer_id, customer_name, issue_date, due_date,
                            status, currency, amount_paid_usd, late_fee_rate_monthly,
                            last_updated_iso, dispute_note, line_items_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            inv["invoice_id"],
                            inv["customer_id"],
                            inv["customer_name"],
                            inv["issue_date"],
                            inv["due_date"],
                            inv["status"],
                            inv["currency"],
                            inv["amount_paid_usd"],
                            inv["late_fee_rate_monthly"],
                            inv["last_updated_iso"],
                            inv["dispute_note"],
                            json.dumps(inv["line_items"]),
                        ),
                    )
                conn.commit()

    def _row_to_invoice(self, row: sqlite3.Row) -> InvoiceRecord:
        items = [LineItem(**item) for item in json.loads(row["line_items_json"])]
        return InvoiceRecord(
            invoice_id=row["invoice_id"],
            customer_id=row["customer_id"],
            customer_name=row["customer_name"],
            issue_date=date.fromisoformat(row["issue_date"]),
            due_date=date.fromisoformat(row["due_date"]),
            status=InvoiceStatus(row["status"]),
            currency=row["currency"],
            line_items=items,
            amount_paid_usd=row["amount_paid_usd"],
            late_fee_rate_monthly=row["late_fee_rate_monthly"],
            last_updated_iso=row["last_updated_iso"],
            dispute_note=row["dispute_note"],
        )

    def list_invoices(self) -> list[InvoiceRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM invoices ORDER BY invoice_id ASC").fetchall()
        return [self._row_to_invoice(r) for r in rows]

    def get_invoice(self, invoice_id: str) -> InvoiceRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM invoices WHERE UPPER(invoice_id) = UPPER(?)",
                (invoice_id.strip(),),
            ).fetchone()
        return self._row_to_invoice(row) if row else None

    def get_last_updated_iso(self, invoice_id: str) -> str | None:
        """Lightweight Point-in-Time freshness check without full row deserialization."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_updated_iso FROM invoices WHERE UPPER(invoice_id) = UPPER(?)",
                (invoice_id.strip(),),
            ).fetchone()
        return str(row["last_updated_iso"]) if row else None

    def upsert_invoice(self, invoice: InvoiceRecord) -> None:
        """Insert or update an invoice record (used by tests and ledger updates)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO invoices (
                    invoice_id, customer_id, customer_name, issue_date, due_date,
                    status, currency, amount_paid_usd, late_fee_rate_monthly,
                    last_updated_iso, dispute_note, line_items_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(invoice_id) DO UPDATE SET
                    customer_id=excluded.customer_id,
                    customer_name=excluded.customer_name,
                    issue_date=excluded.issue_date,
                    due_date=excluded.due_date,
                    status=excluded.status,
                    currency=excluded.currency,
                    amount_paid_usd=excluded.amount_paid_usd,
                    late_fee_rate_monthly=excluded.late_fee_rate_monthly,
                    last_updated_iso=excluded.last_updated_iso,
                    dispute_note=excluded.dispute_note,
                    line_items_json=excluded.line_items_json
                """,
                (
                    invoice.invoice_id,
                    invoice.customer_id,
                    invoice.customer_name,
                    invoice.issue_date.isoformat(),
                    invoice.due_date.isoformat(),
                    invoice.status.value,
                    invoice.currency,
                    invoice.amount_paid_usd,
                    invoice.late_fee_rate_monthly,
                    invoice.last_updated_iso,
                    invoice.dispute_note,
                    json.dumps([li.model_dump() for li in invoice.line_items]),
                ),
            )
            conn.commit()

    def _all_invoice_ids(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT invoice_id FROM invoices ORDER BY invoice_id ASC").fetchall()
        return [str(r["invoice_id"]) for r in rows]

    def resolve_invoice_id(
        self,
        utterance: str,
        explicit_invoice_id: str | None = None,
    ) -> InvoiceIdResolution:
        """Return an invoice ID only if every ID reference points to the same invoice.

        References are the structured ID, full IDs and cued four-digit suffixes. Any malformed,
        unknown, ambiguous or conflicting reference returns no ID, even beside a valid one.
        Names are never used. This is not authentication: a valid ID still opens its record.
        """
        refs, malformed = _collect_id_references(utterance or "", explicit_invoice_id)
        if malformed:
            return InvoiceIdResolution(None, "malformed")
        if not refs:
            return InvoiceIdResolution(None, "no_id")

        known = self._all_invoice_ids()
        matched: set[str] = set()
        ambiguous = False
        for kind, value in refs:
            if kind == "full":
                hits = [i for i in known if i.upper() == value]
            else:
                hits = [i for i in known if i.rsplit("-", 1)[-1] == value]
            if not hits:
                return InvoiceIdResolution(None, "unknown")
            ambiguous = ambiguous or len(hits) > 1
            matched.update(hits)
        if ambiguous:
            return InvoiceIdResolution(None, "ambiguous")
        if len(matched) > 1:
            return InvoiceIdResolution(None, "conflicting")
        return InvoiceIdResolution(matched.pop(), "matched")

    def semantic_file_route(
        self,
        utterance: str,
        explicit_invoice_id: str | None = None,
    ) -> InvoiceRecord | None:
        """Load the whole record chosen by `resolve_invoice_id` (IDs only, never names)."""
        invoice_id = self.resolve_invoice_id(utterance, explicit_invoice_id).invoice_id
        return self.get_invoice(invoice_id) if invoice_id else None


def compute_ar_contract(invoice: InvoiceRecord, as_of: date) -> CalculationContract:
    """Deterministic Python invoice calculation and cross-footing check."""
    subtotal = invoice.computed_subtotal
    tax = invoice.computed_tax
    total = invoice.computed_total
    cross_footing_ok = abs((subtotal + tax) - total) < 0.01

    principal = invoice.outstanding_principal
    if invoice.status == InvoiceStatus.PAID or principal <= 0.0:
        days_past_due = 0
        aging_bucket = "current"
        late_fee = 0.0
    else:
        days_past_due = max(0, (as_of - invoice.due_date).days)
        if days_past_due == 0:
            aging_bucket = "current"
        elif days_past_due <= 30:
            aging_bucket = "1-30"
        elif days_past_due <= 60:
            aging_bucket = "31-60"
        elif days_past_due <= 90:
            aging_bucket = "61-90"
        else:
            aging_bucket = "90+"

        # Simple monthly pro-rata late fee (30-day month basis), waived if disputed or current
        if days_past_due > 0 and invoice.status != InvoiceStatus.DISPUTED:
            months_late = days_past_due / 30.0
            late_fee = round(principal * invoice.late_fee_rate_monthly * months_late, 2)
        else:
            late_fee = 0.0

    total_due = round(principal + late_fee, 2)
    expr = (
        f"subtotal={subtotal:.2f} + tax={tax:.2f} = total={total:.2f}; "
        f"principal=max(0, {total:.2f}-{invoice.amount_paid_usd:.2f})={principal:.2f}; "
        f"days_past_due={days_past_due}; late_fee={late_fee:.2f}; total_due={total_due:.2f}"
    )

    return CalculationContract(
        invoice_id=invoice.invoice_id,
        as_of_date=as_of,
        subtotal_usd=subtotal,
        tax_usd=tax,
        invoice_total_usd=total,
        amount_paid_usd=invoice.amount_paid_usd,
        outstanding_principal_usd=principal,
        days_past_due=days_past_due,
        aging_bucket=aging_bucket,
        accrued_late_fee_usd=late_fee,
        total_balance_due_usd=total_due,
        cross_footing_ok=cross_footing_ok,
        python_expression_audit=expr,
    )
