"""In-memory invoice cache with background pre-fetch.

- Background pre-fetch stores full invoice records in memory.
- Foreground lookups resolve the invoice ID first, then use a cached record only if
  `last_updated_iso` still matches SQLite. Otherwise they reload the record.

Idea adapted from arXiv:2603.02206. The citation is unverified, and the paper is not reproduced
here. No voice latency has been measured.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from app.ledger import ARLedger
from app.models import InvoiceRecord


@dataclass
class CachedInvoiceContext:
    invoice: InvoiceRecord
    last_updated_iso: str
    cached_at_monotonic: float
    evidence_summary: str


class VoiceAgentRAGCache:
    def __init__(self, ledger: ARLedger) -> None:
        self.ledger = ledger
        self._store: dict[str, CachedInvoiceContext] = {}

    def _build_evidence_summary(self, inv: InvoiceRecord) -> str:
        items_str = "; ".join(
            f"{li.sku} ({li.description}): {li.quantity} x ${li.unit_price_usd:.2f} "
            f"+ {int(li.tax_rate * 100)}% tax = ${li.line_total:.2f}"
            for li in inv.line_items
        )
        return (
            f"Invoice {inv.invoice_id} | Customer: {inv.customer_name} | "
            f"Status: {inv.status.value} | Due: {inv.due_date.isoformat()} | "
            f"Total: ${inv.computed_total:.2f} | Paid: ${inv.amount_paid_usd:.2f} | "
            f"Items: [{items_str}] | Updated: {inv.last_updated_iso}"
        )

    def warm_all(self) -> int:
        """Load every ledger invoice into the cache."""
        invoices = self.ledger.list_invoices()
        now = time.perf_counter()
        for inv in invoices:
            self._store[inv.invoice_id] = CachedInvoiceContext(
                invoice=inv,
                last_updated_iso=inv.last_updated_iso,
                cached_at_monotonic=now,
                evidence_summary=self._build_evidence_summary(inv),
            )
        return len(invoices)

    def _remember(self, inv: InvoiceRecord) -> None:
        self._store[inv.invoice_id] = CachedInvoiceContext(
            invoice=inv,
            last_updated_iso=inv.last_updated_iso,
            cached_at_monotonic=time.perf_counter(),
            evidence_summary=self._build_evidence_summary(inv),
        )

    async def background_prefetch(self, invoice_id: str) -> None:
        """Pre-fetch one invoice in the background, using the same resolver as other lookups."""
        await asyncio.sleep(0)
        inv = self.ledger.semantic_file_route("", invoice_id)
        if inv:
            self._remember(inv)

    def fast_lookup(
        self,
        utterance: str,
        explicit_invoice_id: str | None = None,
    ) -> tuple[InvoiceRecord | None, bool, float]:
        """Resolve the ID first, then use the cached record only if its timestamp is current.

        Cold, warm and worker lookups all use this path, so the cache can't skip the ID checks.
        Returns: (invoice, cache_hit, elapsed_ms)
        """
        t0 = time.perf_counter()

        def elapsed() -> float:
            return round((time.perf_counter() - t0) * 1000, 3)

        invoice_id = self.ledger.resolve_invoice_id(utterance, explicit_invoice_id).invoice_id
        if invoice_id is None:
            return None, False, elapsed()

        cached = self._store.get(invoice_id)
        if cached and self.ledger.get_last_updated_iso(invoice_id) == cached.last_updated_iso:
            return cached.invoice, True, elapsed()

        live = self.ledger.get_invoice(invoice_id)
        if live is None:
            self._store.pop(invoice_id, None)
            return None, False, elapsed()
        self._remember(live)
        return live, False, elapsed()
