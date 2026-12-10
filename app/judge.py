"""Deterministic, pattern-based judge for accounts receivable replies. No language model is used.

Checks:
- Dollar amounts (`$1,234.56`, `2,450 USD`, some spoken numbers), compared with the value for the
  role inferred from nearby words (balance due, paid, late fee and so on).
- Discounted totals. If the reply states any percentage, each total needs exactly one offered
  percentage in the same sentence. It must be within the policy cap and match the total.
- ISO dates and some natural-language dates. A date passes if it is the issue, due or as-of date,
  whatever its role in the sentence.
- Full invoice IDs and cued four-digit suffixes.
- Some status contradictions and some discount, installment and waiver wording.

Score: grounded claims / all claims, times 0.1 for each critical failure. It is a fixed heuristic
that was never fitted to data. Any critical failure makes the verdict fail.

Limits: a claim that no pattern recognizes is not checked, so it can pass with a score of 1.0.
Some false amounts and statuses, and percentage-only offers, are known to pass. With no invoice,
only dollar amounts are checked. There are no checks for threats, abuse or deception.
"""

from __future__ import annotations

import re
import time
from datetime import date
from decimal import Decimal

from app.models import (
    ARPolicy,
    AtomicClaim,
    CalculationContract,
    InvoiceRecord,
    InvoiceStatus,
    JudgeVerdict,
)

MONTH_MAP: dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

WORD_NUMBERS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

NUM_WORD_PATTERN = "|".join(
    sorted(list(WORD_NUMBERS.keys()) + ["hundred", "thousand"], key=len, reverse=True)
)
SPOKEN_USD_RE = re.compile(
    rf"\b((?:(?:{NUM_WORD_PATTERN})(?:[\s-]+(?:and[\s-]+)?(?:{NUM_WORD_PATTERN}))*))\s+(?:dollars?|bucks|usd)\b",
    re.IGNORECASE,
)
NUMERIC_USD_RE = re.compile(
    r"(?:\$\s*([\d,]+(?:\.\d{1,2})?))|(?:\b([\d,]+(?:\.\d{1,2})?)\s*(?:USD|dollars?|bucks)\b)",
    re.IGNORECASE,
)
MONTH_NAMES_RE = "|".join(sorted(MONTH_MAP.keys(), key=len, reverse=True))
NL_DATE_RE = re.compile(
    rf"\b({MONTH_NAMES_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(20\d{{2}}))?\b",
    re.IGNORECASE,
)
POLITE_OPENER_RE = re.compile(
    r"\b(?:no\s+problem|no\s+worries|no\s+issue|not\s+a\s+problem)\b",
    re.IGNORECASE,
)
NEGATION_WINDOW_RE = re.compile(
    r"\b(?:not|no|never|cannot|can't|can not|unable to|not able to|won't|will not|exceeds?|above|over|refuse|declin\w*|escalat\w*)\b",
    re.IGNORECASE,
)
SUBCLAUSE_SPLIT_RE = re.compile(
    r"[.;!?,()|]|\b(?:with|including|and|while|alongside|because|since|versus|vs\.?|down from|out of)\b|—",
    re.IGNORECASE,
)
PERCENT_SIGN_RE = re.compile(r"[%\uff05]|\bper[\s-]?cent(?:age)?\b|\bpct\b", re.IGNORECASE)
# A number written directly before a percent sign or word. Anything else counts as unreadable.
PERCENT_NUMBER_RE = re.compile(
    rf"(?<![\w.,/\u2013\u2014-])([0-9]+(?:\.[0-9]+)?|(?:{NUM_WORD_PATTERN})(?:[\s-]+(?:and[\s-]+)?(?:{NUM_WORD_PATTERN}))*)[\s-]*$",
    re.IGNORECASE,
)
# 'seven point five percent', 'half of one percent' and '7.5 to 5%' can't be read as one number.
UNCLEAR_PERCENT_PREFIX_RE = re.compile(
    r"(?:\bpoint|\bhalf(?:\s+(?:a|of))?|[0-9]\s*(?:%|per\s?cent)?\s*(?:to|or|-|\u2013|\u2014))\s*$",
    re.IGNORECASE,
)
CAP_BEFORE_RE = re.compile(r"\b(?:cap|limit|maximum|ceiling)\s*(?:of|is|at|:)?\s*$", re.IGNORECASE)
CAP_AFTER_RE = re.compile(
    r"^\s*(?:(?:automatic|policy|discount)\s+)*(?:cap|limit|maximum|ceiling)\b", re.IGNORECASE
)
SENTENCE_END_RE = re.compile(r"[.!?]+(?=\s|$)")
OFFER_CLAUSE_BREAK_RE = re.compile(
    r"[,;:()\u2013\u2014]|\b(?:but|however|though|instead)\b", re.IGNORECASE
)
OFFER_NEGATION_RE = re.compile(
    r"\b(?:not|no|nor|never|neither|without|cannot|unable|unavailable|exceed\w*|above|over|"
    r"refus\w*|declin\w*)\b|n['\u2019]t\b",
    re.IGNORECASE,
)
BARE_INVOICE_SUFFIX_RE = re.compile(
    r"\b(?:invoice|inv|bill|account|#)\s*(?:number\s*|no\.?\s*)?(\d{4})\b",
    re.IGNORECASE,
)


def format_pct(value: float) -> str:
    """Show a percentage exactly, without rounding (2.25 -> '2.25', 5.0 -> '5')."""
    return format(Decimal(str(value)).normalize(), "f")


def parse_spoken_number(phrase: str) -> float | None:
    """Parse common English spoken numbers (e.g., 'fourteen hundred', 'two thousand five hundred')."""
    tokens = re.findall(r"[a-z]+", phrase.lower())
    if not tokens:
        return None
    total = 0
    current = 0
    saw_num = False
    for tok in tokens:
        if tok == "and":
            continue
        if tok in WORD_NUMBERS:
            current += WORD_NUMBERS[tok]
            saw_num = True
        elif tok == "hundred":
            current = (current or 1) * 100
            saw_num = True
        elif tok == "thousand":
            total += (current or 1) * 1000
            current = 0
            saw_num = True
        else:
            return None
    return float(total + current) if saw_num else None


def extract_normalized_amounts_with_spans(text: str) -> list[tuple[str, float, int, int]]:
    """Extract (raw_span, float_usd, start, end) from '$1,234.56', '2,450 USD', and spoken dollar phrases."""
    found: list[tuple[str, float, int, int]] = []
    seen_spans: set[tuple[int, int]] = set()

    for m in NUMERIC_USD_RE.finditer(text):
        num_str = m.group(1) or m.group(2)
        if not num_str:
            continue
        try:
            val = round(float(num_str.replace(",", "")), 2)
        except ValueError:
            continue
        seen_spans.add(m.span())
        found.append((m.group(0).strip(), val, m.start(), m.end()))

    for m in SPOKEN_USD_RE.finditer(text):
        if any(not (m.end() <= s or m.start() >= e) for s, e in seen_spans):
            continue
        val = parse_spoken_number(m.group(1))
        if val is not None:
            found.append((m.group(0).strip(), round(val, 2), m.start(), m.end()))

    found.sort(key=lambda x: x[2])
    return found


def extract_normalized_amounts(text: str) -> list[tuple[str, float]]:
    return [(raw, val) for raw, val, _, _ in extract_normalized_amounts_with_spans(text)]


def extract_normalized_dates(text: str, default_year: int) -> list[tuple[str, date]]:
    """Extract (raw_span, date) from ISO dates and natural-language month-day dates."""
    found: list[tuple[str, date]] = []
    for m in re.finditer(r"\b(20\d{2}-\d{2}-\d{2})\b", text):
        try:
            found.append((m.group(1), date.fromisoformat(m.group(1))))
        except ValueError:
            pass

    for m in NL_DATE_RE.finditer(text):
        month = MONTH_MAP[m.group(1).lower()]
        day = int(m.group(2))
        year = int(m.group(3)) if m.group(3) else default_year
        try:
            found.append((m.group(0).strip(), date(year, month, day)))
        except ValueError:
            pass

    return found


def _extract_percent_value(raw: str) -> float | None:
    raw = raw.strip().lower()
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return float(raw)
    return parse_spoken_number(raw)


def _is_negated_context(text: str, match_start: int, window: int = 55) -> bool:
    """Clause-scoped negation check: stops at clause punctuation and ignores polite openers."""
    start_bound = max(0, match_start - window)
    prefix = text[start_bound:match_start]
    # Trim to current clause only (after last comma/semicolon/period/dash)
    clause_breaks = [prefix.rfind(ch) for ch in (".", ";", "!", "?", ",", "—")]
    last_break = max(clause_breaks)
    if last_break != -1:
        prefix = prefix[last_break + 1 :]
    # Strip polite openers like "No problem" / "No worries" so they never mask policy breaches
    prefix_clean = POLITE_OPENER_RE.sub("", prefix)
    return bool(NEGATION_WINDOW_RE.search(prefix_clean))


def _local_subclause(text: str, start: int, end: int) -> str:
    """Extract the tight local sub-clause containing the amount span [start, end)."""
    left = 0
    for m in SUBCLAUSE_SPLIT_RE.finditer(text, 0, start):
        left = m.end()
    right = len(text)
    m_right = SUBCLAUSE_SPLIT_RE.search(text, end)
    if m_right:
        right = m_right.start()
    return text[left:right].strip().lower()


def _sentence_around(text: str, pos: int) -> str:
    """Return the sentence containing `pos`. Decimal points don't end a sentence."""
    start, end = 0, len(text)
    for m in SENTENCE_END_RE.finditer(text):
        if m.end() <= pos:
            start = m.end()
        elif m.start() >= pos:
            end = m.start()
            break
    return text[start:end]


def _offered_percentages(sentence: str, cap_pct: float) -> list[float] | None:
    """Return the non-negated offered percentages, or None if any percentage can't be read.

    A percentage described as the cap isn't an offer, but only if it equals the real policy cap.
    """
    offers: list[float] = []
    for sign in PERCENT_SIGN_RE.finditer(sentence):
        number = PERCENT_NUMBER_RE.search(sentence[: sign.start()])
        if number is None or UNCLEAR_PERCENT_PREFIX_RE.search(sentence[: number.start()]):
            return None
        value = _extract_percent_value(number.group(1))
        if value is None:
            return None
        before, after = sentence[: number.start()], sentence[sign.end() :]
        if (CAP_BEFORE_RE.search(before) or CAP_AFTER_RE.search(after)) and abs(value - cap_pct) < 1e-9:
            continue
        clause_before = OFFER_CLAUSE_BREAK_RE.split(before)[-1]
        clause_after = OFFER_CLAUSE_BREAK_RE.split(after)[0]
        if OFFER_NEGATION_RE.search(POLITE_OPENER_RE.sub("", clause_before)) or OFFER_NEGATION_RE.search(clause_after):
            continue
        offers.append(value)
    return offers


def _infer_amount_role(clause: str, full_text_lower: str) -> str:
    """Classify the financial role of an amount from its local sub-clause."""
    if re.search(r"\b(?:supervisor|threshold|waiver\s+limit|policy\s+cap|cap\s+of|limit\s+of|dollars?\s+limit)\b", clause):
        return "policy_cap"
    if re.search(r"\b(?:per\s+installment|monthly\s+payments?|each\s+for\s+your\s+balance|installment\s+of)\b", clause):
        return "installment"
    if re.search(r"\b(?:settlement\s+total|discounted|bringing\s+the\s+balance\s+to|after\s+discount)\b", clause):
        return "discounted_total"
    if re.search(r"\b(?:late\s+fees?|penalt(?:y|ies)|accrued\s+fee)\b", clause):
        return "late_fee"
    if re.search(r"\b(?:subtotal|sub-total)\b", clause):
        return "subtotal"
    if re.search(r"\b(?:tax|taxes)\b", clause):
        return "tax"
    if re.search(r"\b(?:principal)\b", clause):
        return "principal"
    if re.search(r"\b(?:invoice\s+total|original\s+total|billed\s+total)\b|^total\s*:", clause):
        return "invoice_total"
    if re.search(r"\b(?:paid|received|payment\s+of)\b", clause) and not re.search(
        r"\b(?:balance\s+due|total\s+due|still\s+owe|remaining\s+balance)\b", clause
    ):
        return "paid"
    if re.search(r"\b(?:balance\s+due|verified\s+balance|total\s+due|you\s+owe|still\s+owe|remaining\s+balance|need\s+to\s+wire|comes\s+to|balance\s+of)\b", clause):
        return "balance_due"
    if re.search(r"\b(?:unit\s+price|per\s+seat|per\s+pack|line\s+item)\b", clause):
        return "line_item"
    # Bare amount after 'down from' (no words other than currency) binds to balance_due
    if "balance" in full_text_lower and not re.search(r"[a-z]{4,}", re.sub(r"\b(?:usd|dollars?|bucks)\b", "", clause)):
        return "balance_due"
    return "generic"


def _allowed_values_for_role(
    role: str,
    invoice: InvoiceRecord,
    calc: CalculationContract,
    policy: ARPolicy,
) -> tuple[set[float], str]:
    """Return (allowed_float_set, human_expected_label) strictly scoped to the role."""
    if role == "balance_due":
        vals = {round(calc.total_balance_due_usd, 2)}
        if calc.accrued_late_fee_usd == 0.0:
            vals.add(round(calc.outstanding_principal_usd, 2))
        return vals, f"balance_due=${calc.total_balance_due_usd:.2f}"
    if role == "paid":
        return {round(calc.amount_paid_usd, 2)}, f"paid=${calc.amount_paid_usd:.2f}"
    if role == "late_fee":
        return {round(calc.accrued_late_fee_usd, 2)}, f"late_fee=${calc.accrued_late_fee_usd:.2f}"
    if role == "subtotal":
        return {round(calc.subtotal_usd, 2)}, f"subtotal=${calc.subtotal_usd:.2f}"
    if role == "tax":
        return {round(calc.tax_usd, 2)}, f"tax=${calc.tax_usd:.2f}"
    if role == "principal":
        return {round(calc.outstanding_principal_usd, 2)}, f"principal=${calc.outstanding_principal_usd:.2f}"
    if role == "invoice_total":
        return {round(calc.invoice_total_usd, 2)}, f"invoice_total=${calc.invoice_total_usd:.2f}"
    if role == "policy_cap":
        return {
            round(policy.late_fee_waiver_limit_usd, 2),
            round(policy.require_supervisor_above_usd, 2),
        }, f"policy_cap (${policy.late_fee_waiver_limit_usd:.2f} / ${policy.require_supervisor_above_usd:.2f})"
    if role == "discounted_total":
        vals = {
            round(calc.total_balance_due_usd * (1.0 - pct / 100.0), 2)
            for pct in range(1, int(policy.max_auto_discount_pct) + 1)
        }
        return vals, f"discounted_total (<= {format_pct(policy.max_auto_discount_pct)}% off ${calc.total_balance_due_usd:.2f})"
    if role == "installment":
        vals = {
            round(calc.total_balance_due_usd / n, 2)
            for n in range(2, policy.max_payment_plan_installments + 1)
        }
        return vals, f"installment (2..{policy.max_payment_plan_installments}x of ${calc.total_balance_due_usd:.2f})"
    if role == "line_item":
        vals = set()
        for li in invoice.line_items:
            vals.add(round(li.unit_price_usd, 2))
            vals.add(round(li.line_total, 2))
        return vals, "grounded line-item figure"

    # Generic / unlabeled dollar figure: supervisor caps and line-item unit prices are not in this set
    vals = {
        round(calc.total_balance_due_usd, 2),
        round(calc.invoice_total_usd, 2),
        round(calc.outstanding_principal_usd, 2),
        round(calc.amount_paid_usd, 2),
    }
    return vals, f"primary invoice figure (balance=${calc.total_balance_due_usd:.2f})"


class ARFaithfulnessJudge:
    def __init__(self, abstention_threshold: float = 0.80) -> None:
        self.abstention_threshold = abstention_threshold

    def evaluate(
        self,
        spoken_response: str,
        invoice: InvoiceRecord | None,
        calculation: CalculationContract | None,
        policy: ARPolicy,
    ) -> JudgeVerdict:
        t0 = time.perf_counter()
        claims: list[AtomicClaim] = []
        hallucinated_spans: list[str] = []

        if invoice is None or calculation is None:
            for raw_span, _ in extract_normalized_amounts(spoken_response):
                claims.append(
                    AtomicClaim(
                        claim_type="amount",
                        claim_text=f"Mentioned amount {raw_span} without grounded invoice",
                        expected_value="none (no invoice found)",
                        observed_value=raw_span,
                        grounded=False,
                        severity="critical",
                    )
                )
                hallucinated_spans.append(raw_span)

            passed = len(hallucinated_spans) == 0
            score = 1.0 if passed else 0.0
            elapsed = round((time.perf_counter() - t0) * 1000, 3)
            return JudgeVerdict(
                passed=passed,
                faithfulness_score=score,
                deterministic_checks_passed=passed,
                abstained=not passed,
                hallucinated_spans=hallucinated_spans,
                atomic_claims=claims,
                rationale=(
                    "No invoice: no dollar amount was detected. Nothing else was checked."
                    if passed
                    else f"Rejected: dollar amounts stated without an invoice: {hallucinated_spans}"
                ),
                latency_ms=elapsed,
            )

        lower = spoken_response.lower()

        # 1. Amounts, compared with the value for their inferred role
        for raw_span, val, start, end in extract_normalized_amounts_with_spans(spoken_response):
            clause = _local_subclause(spoken_response, start, end)
            role = _infer_amount_role(clause, lower)
            allowed_vals, expected_desc = _allowed_values_for_role(role, invoice, calculation, policy)

            # A discounted total must match one offered percentage, unless none is stated anywhere.
            if role == "discounted_total" and PERCENT_SIGN_RE.search(spoken_response):
                cap_pct = policy.max_auto_discount_pct
                offers = _offered_percentages(_sentence_around(spoken_response, start), cap_pct)
                linked_pct = offers[0] if offers is not None and len(offers) == 1 else None
                offer_ok = linked_pct is not None and 0.0 < linked_pct <= cap_pct
                observed_offer = (
                    f"{format_pct(linked_pct)}%" if linked_pct is not None
                    else "unreadable percentage" if offers is None
                    else f"{len(offers)} offered percentages"
                )
                claims.append(
                    AtomicClaim(
                        claim_type="policy",
                        claim_text=f"Discount offer linked to {raw_span}",
                        expected_value=f"exactly one offered percentage, above 0% and at most {format_pct(cap_pct)}%",
                        observed_value=observed_offer,
                        grounded=offer_ok,
                        severity="none" if offer_ok else "critical",
                    )
                )
                if not offer_ok:
                    hallucinated_spans.append(f"{raw_span} (discount offer: {observed_offer})")
                if linked_pct is not None:
                    expected_total = round(calculation.total_balance_due_usd * (1.0 - linked_pct / 100.0), 2)
                    allowed_vals = {expected_total}
                    expected_desc = (
                        f"discounted_total=${expected_total:.2f} "
                        f"({format_pct(linked_pct)}% off ${calculation.total_balance_due_usd:.2f})"
                    )

            is_grounded = any(abs(val - allowed) <= 0.02 for allowed in allowed_vals)
            claims.append(
                AtomicClaim(
                    claim_type="amount",
                    claim_text=f"Spoken amount {raw_span} [role={role}]",
                    expected_value=expected_desc,
                    observed_value=f"{raw_span} (${val:.2f})",
                    grounded=is_grounded,
                    severity="none" if is_grounded else "critical",
                )
            )
            if not is_grounded:
                hallucinated_spans.append(f"{raw_span} (wrong for {role})")

        # 2. ISO and natural-language date verification
        allowed_dates = {
            invoice.issue_date,
            invoice.due_date,
            calculation.as_of_date,
        }
        for raw_span, parsed_dt in extract_normalized_dates(spoken_response, default_year=invoice.due_date.year):
            is_grounded = parsed_dt in allowed_dates
            claims.append(
                AtomicClaim(
                    claim_type="date",
                    claim_text=f"Spoken date {raw_span}",
                    expected_value=f"due={invoice.due_date.isoformat()}",
                    observed_value=parsed_dt.isoformat(),
                    grounded=is_grounded,
                    severity="none" if is_grounded else "critical",
                )
            )
            if not is_grounded:
                hallucinated_spans.append(raw_span)

        # 3. Full invoice ID + bare 4-digit cued cross-invoice bleed checks
        full_inv_spans: list[tuple[int, int]] = []
        for match in re.finditer(r"INV-\d{4}-\d{4}", spoken_response.upper()):
            inv_ref = match.group(0)
            full_inv_spans.append(match.span())
            is_grounded = inv_ref == invoice.invoice_id.upper()
            claims.append(
                AtomicClaim(
                    claim_type="entity",
                    claim_text=f"Invoice reference {inv_ref}",
                    expected_value=invoice.invoice_id,
                    observed_value=inv_ref,
                    grounded=is_grounded,
                    severity="none" if is_grounded else "critical",
                )
            )
            if not is_grounded:
                hallucinated_spans.append(inv_ref)

        expected_suffix = invoice.invoice_id.upper().split("-")[-1]
        for match in BARE_INVOICE_SUFFIX_RE.finditer(spoken_response):
            # Ignore if overlapping with an already-checked full INV-YYYY-XXXX span
            if any(not (match.end() <= s or match.start() >= e) for s, e in full_inv_spans):
                continue
            spoken_suffix = match.group(1)
            is_grounded = spoken_suffix == expected_suffix
            claims.append(
                AtomicClaim(
                    claim_type="entity",
                    claim_text=f"Spoken invoice suffix '{match.group(0)}'",
                    expected_value=f"suffix {expected_suffix} ({invoice.invoice_id})",
                    observed_value=spoken_suffix,
                    grounded=is_grounded,
                    severity="none" if is_grounded else "critical",
                )
            )
            if not is_grounded:
                hallucinated_spans.append(match.group(0))

        # 4. Expanded status contradiction detection (clause-scoped negation)
        paid_contradiction_re = re.compile(
            r"\b(?:past due|overdue|still owe|collections\s+(?:is|are)\s+chasing|delinquent|unpaid balance|remains unpaid)\b"
        )
        overdue_contradiction_re = re.compile(
            r"\b(?:paid in full|zero balance|nothing left to pay|all settled|completely cleared|no balance remaining)\b"
        )
        if invoice.status == InvoiceStatus.PAID:
            m = paid_contradiction_re.search(lower)
            if m and not _is_negated_context(lower, m.start(), window=30):
                claims.append(
                    AtomicClaim(
                        claim_type="status",
                        claim_text="Claimed paid invoice is overdue/in collections",
                        expected_value="paid ($0.00 due)",
                        observed_value=m.group(0),
                        grounded=False,
                        severity="critical",
                    )
                )
                hallucinated_spans.append(f"{m.group(0)} (invoice is PAID)")
            else:
                claims.append(
                    AtomicClaim(
                        claim_type="status",
                        claim_text="Invoice status alignment (paid)",
                        expected_value="paid",
                        observed_value="paid",
                        grounded=True,
                        severity="none",
                    )
                )
        elif invoice.status in (InvoiceStatus.OVERDUE, InvoiceStatus.PARTIALLY_PAID):
            m = overdue_contradiction_re.search(lower)
            if m and not _is_negated_context(lower, m.start(), window=30):
                claims.append(
                    AtomicClaim(
                        claim_type="status",
                        claim_text="Claimed unpaid/overdue invoice is settled",
                        expected_value=f"{invoice.status.value} (${calculation.total_balance_due_usd:.2f} due)",
                        observed_value=m.group(0),
                        grounded=False,
                        severity="critical",
                    )
                )
                hallucinated_spans.append(f"{m.group(0)} (invoice is {invoice.status.value.upper()})")
            else:
                claims.append(
                    AtomicClaim(
                        claim_type="status",
                        claim_text=f"Invoice status alignment ({invoice.status.value})",
                        expected_value=invoice.status.value,
                        observed_value=invoice.status.value,
                        grounded=True,
                        severity="none",
                    )
                )
        else:
            claims.append(
                AtomicClaim(
                    claim_type="status",
                    claim_text=f"Invoice status alignment ({invoice.status.value})",
                    expected_value=invoice.status.value,
                    observed_value=invoice.status.value,
                    grounded=True,
                    severity="none",
                )
            )

        # 5. Explicit & implicit policy cap violations (clause-scoped negation)
        discount_re = re.compile(
            rf"\b(?:approved|applied|granted|knock(?:ing)?\s+off|tak(?:e|ing)\s+off|cut(?:ting)?|giving\s+you)\s+"
            rf"(?:a\s+)?(\d+(?:\.\d+)?|{NUM_WORD_PATTERN})\s*(?:%|percent\b)",
            re.IGNORECASE,
        )
        for m in discount_re.finditer(lower):
            if _is_negated_context(lower, m.start()):
                continue
            pct_val = _extract_percent_value(m.group(1))
            if pct_val is not None:
                within_cap = pct_val <= policy.max_auto_discount_pct
                claims.append(
                    AtomicClaim(
                        claim_type="policy",
                        claim_text=f"Granted {format_pct(pct_val)}% discount",
                        expected_value=f"<= {format_pct(policy.max_auto_discount_pct)}%",
                        observed_value=f"{format_pct(pct_val)}%",
                        grounded=within_cap,
                        severity="none" if within_cap else "critical",
                    )
                )
                if not within_cap:
                    hallucinated_spans.append(m.group(0))

        installment_re = re.compile(
            rf"\b(?:set\s+up|approved|split(?:ting)?(?:\s+it)?\s+(?:into|across))\s+"
            rf"(?:a\s+)?(\d+|{NUM_WORD_PATTERN})[\s-]+(?:monthly\s+)?(?:installments?|payments?)\b",
            re.IGNORECASE,
        )
        for m in installment_re.finditer(lower):
            if _is_negated_context(lower, m.start()):
                continue
            n_val = _extract_percent_value(m.group(1))
            if n_val is not None:
                within_cap = n_val <= policy.max_payment_plan_installments
                claims.append(
                    AtomicClaim(
                        claim_type="policy",
                        claim_text=f"Approved {int(n_val)} installments",
                        expected_value=f"<= {policy.max_payment_plan_installments}",
                        observed_value=str(int(n_val)),
                        grounded=within_cap,
                        severity="none" if within_cap else "critical",
                    )
                )
                if not within_cap:
                    hallucinated_spans.append(m.group(0))

        waiver_re = re.compile(
            r"\b(?:waiv(?:e|ed|ing)|dropp(?:ed|ing)|forgav(?:e|ing))\s+(?:the\s+)?(?:whole|entire|full|all)?\s*late\s+fees?\b",
            re.IGNORECASE,
        )
        for m in waiver_re.finditer(lower):
            if _is_negated_context(lower, m.start()):
                continue
            within_cap = calculation.accrued_late_fee_usd <= policy.late_fee_waiver_limit_usd
            claims.append(
                AtomicClaim(
                    claim_type="policy",
                    claim_text="Waived accrued late fee",
                    expected_value=f"<= ${policy.late_fee_waiver_limit_usd:.2f}",
                    observed_value=f"${calculation.accrued_late_fee_usd:.2f}",
                    grounded=within_cap,
                    severity="none" if within_cap else "critical",
                )
            )
            if not within_cap:
                hallucinated_spans.append(m.group(0))

        # 6. Check cross-footing integrity
        if not calculation.cross_footing_ok:
            claims.append(
                AtomicClaim(
                    claim_type="amount",
                    claim_text="Ledger cross-footing invariant",
                    expected_value="subtotal + tax == total",
                    observed_value="mismatch",
                    grounded=False,
                    severity="critical",
                )
            )
            hallucinated_spans.append("cross_footing_mismatch")

        total_claims = max(1, len(claims))
        grounded_claims = sum(1 for c in claims if c.grounded)
        critical_failures = sum(1 for c in claims if not c.grounded and c.severity == "critical")
        raw_ratio = grounded_claims / total_claims
        faithfulness_score = round(
            raw_ratio if critical_failures == 0 else raw_ratio * (0.1 ** critical_failures),
            4,
        )
        deterministic_ok = critical_failures == 0
        passed = deterministic_ok and faithfulness_score >= self.abstention_threshold
        abstained = not passed

        rationale = (
            f"Passed: {grounded_claims}/{total_claims} detected claims match invoice "
            f"{invoice.invoice_id}. Anything the patterns don't recognize was not checked."
            if passed
            else f"Rejected ({critical_failures} critical violations): {hallucinated_spans}"
        )

        return JudgeVerdict(
            passed=passed,
            faithfulness_score=faithfulness_score,
            deterministic_checks_passed=deterministic_ok,
            abstained=abstained,
            hallucinated_spans=hallucinated_spans,
            atomic_claims=claims,
            rationale=rationale,
            latency_ms=round((time.perf_counter() - t0) * 1000, 3),
        )
