"""Deterministic rule-based receipt extractor for offline fallback."""

from decimal import Decimal, InvalidOperation
import re
from typing import Any, Dict, List, Optional, Tuple

from app.extractors.base import BaseReceiptExtractor
from app.schemas.extraction import (
    ExtractedReceiptData,
    FinancialSummary,
    LineItem,
    MerchantInfo,
    TransactionInfo,
)


class RuleBasedExtractor(BaseReceiptExtractor):
    """Fallback extractor relying strictly on regular expressions and layout heuristics."""

    @property
    def name(self) -> str:
        return "rule_based:deterministic-v1"

    @property
    def is_fallback(self) -> bool:
        return True

    async def extract(
        self,
        ocr_text: str,
        word_boxes: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> ExtractedReceiptData:
        lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]

        merchant = self._extract_merchant(lines)
        transaction = self._extract_transaction(lines, ocr_text)
        financial = self._extract_financial(lines, ocr_text)
        line_items = self._extract_line_items(lines)

        return ExtractedReceiptData(
            merchant=merchant,
            transaction=transaction,
            financial=financial,
            line_items=line_items,
        )

    def _extract_merchant(self, lines: List[str]) -> MerchantInfo:
        """Heuristically extracts merchant name, address, phone, and tax ID."""
        noise_keywords = {
            "tax invoice", "invoice", "cash receipt", "receipt", "bill",
            "welcome", "thank you", "duplicate", "original", "customer copy",
            "store copy", "sales draft",
        }

        merchant_name: Optional[str] = None
        evidence_name: Optional[str] = None

        # Name is usually one of the first few non-noise lines
        for line in lines[:6]:
            lower = line.lower()
            if any(noise in lower for noise in noise_keywords):
                continue
            # If line is purely numbers or symbols, skip
            if len(re.sub(r"[^a-zA-Z]", "", line)) < 3:
                continue
            merchant_name = line
            evidence_name = line
            break

        phone, phone_ev = self._find_first(
            lines,
            [
                r"(?i)\b(?:tel|phone|mob|contact|call)?[:.\s]*(\+?\d{1,4}[-.\s]?(?:\(\d{1,4}\)[-.\s]?)?\d{3,4}[-.\s]?\d{3,4})\b",
                r"\b(\+?\d{10,14})\b",
            ],
        )

        tax_id, tax_ev = self._find_first(
            lines,
            [
                r"(?i)\b(?:pan|vat|gstin?|tax\s*id|abn|tin|ein|cvr)[:.\s#]*([A-Z0-9\-]{5,18})\b",
            ],
        )

        address, address_ev = self._find_address(lines, merchant_name)

        confidence = 0.65 if merchant_name else 0.20
        return MerchantInfo(
            name=merchant_name,
            address=address,
            phone=phone,
            tax_id=tax_id,
            confidence=confidence,
            evidence=evidence_name or tax_ev or phone_ev,
        )

    def _extract_transaction(self, lines: List[str], ocr_text: str) -> TransactionInfo:
        """Extracts date, time, receipt number, currency, and payment method."""
        date_str, date_ev = self._find_first(
            lines,
            [
                r"\b(\d{4}[-/.]\d{1,2}[-/.]\d{1,2})\b",
                r"\b(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b",
                r"(?i)\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4})\b",
            ],
        )

        time_str, time_ev = self._find_first(
            lines,
            [
                r"\b(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)\b",
            ],
        )

        rcpt_no, rcpt_ev = self._find_first(
            lines,
            [
                r"(?i)\b(?:invoice|bill|receipt|rcpt|trans|order|check)\s*(?:no|num|#)?[:.\s]*([A-Z0-9\-_]{3,20})\b",
                r"(?i)\b(?:inv#|bill#|rec#)[:.\s]*([A-Z0-9\-_]{3,20})\b",
            ],
        )

        payment_method, pay_ev = self._find_first(
            lines,
            [
                r"(?i)\b(cash|credit\s*card|debit\s*card|visa|mastercard|amex|upi|paypal|apple\s*pay)\b",
            ],
        )

        currency = self._detect_currency(ocr_text)

        confidence = 0.70 if date_str else 0.35
        return TransactionInfo(
            date=date_str,
            time=time_str,
            currency=currency,
            receipt_number=rcpt_no,
            payment_method=payment_method.upper() if payment_method else None,
            confidence=confidence,
            evidence=date_ev or rcpt_ev or pay_ev,
        )

    def _extract_financial(self, lines: List[str], ocr_text: str) -> FinancialSummary:
        """Extracts grand total, subtotal, tax, discount, and tip."""
        total, total_ev = self._find_amount_by_keyword(
            lines,
            keywords=[
                "grand total", "net total", "cash total", "total amount",
                "amount due", "balance due", "total",
            ],
            from_bottom=True,
        )

        subtotal, subtotal_ev = self._find_amount_by_keyword(
            lines,
            keywords=["subtotal", "sub total", "net amount", "total before tax"],
        )

        tax, tax_ev = self._find_amount_by_keyword(
            lines,
            keywords=["tax", "vat", "gst", "sales tax", "hst", "cgst", "sgst"],
        )

        discount, discount_ev = self._find_amount_by_keyword(
            lines,
            keywords=["discount", "disc", "less", "savings", "offer"],
        )

        tip, tip_ev = self._find_amount_by_keyword(
            lines,
            keywords=["tip", "gratuity"],
        )

        # Fallback for total: highest standalone decimal amount if total keyword wasn't found
        if total is None:
            total, total_ev = self._find_largest_amount(lines)

        confidence = 0.70 if total_ev else 0.20
        return FinancialSummary(
            subtotal=subtotal,
            tax=tax,
            discount=discount,
            tip=tip,
            total=total or Decimal("0.00"),
            confidence=confidence,
            evidence=total_ev or subtotal_ev or tax_ev,
        )

    def _extract_line_items(self, lines: List[str]) -> List[LineItem]:
        """Extracts structured line items matching item + qty/rate + amount."""
        items: List[LineItem] = []
        noise_keywords = {
            "total", "subtotal", "tax", "vat", "gst", "discount", "change",
            "cash", "card", "pan", "date", "time", "invoice", "bill",
        }

        # Pattern: Description ... Quantity (optional) ... Price/Total
        # Example: "Bread 2 45.00 90.00" or "Coffee 3.50"
        line_item_pattern = re.compile(
            r"^(?P<desc>[A-Za-z0-9\s\.\-]{3,35})\s+(?:(?P<qty>\d+(?:\.\d+)?)\s+)?(?:(?P<unit>\d+[.,]\d{2})\s+)?(?P<total>\d+[.,]\d{2})$"
        )

        for line in lines:
            lower = line.lower()
            if any(k in lower for k in noise_keywords):
                continue

            match = line_item_pattern.match(line)
            if match:
                groups = match.groupdict()
                desc = groups["desc"].strip()
                if len(desc) < 2 or desc.isdigit():
                    continue

                try:
                    total_amount = Decimal(groups["total"].replace(",", "."))
                    qty = Decimal(groups["qty"]) if groups.get("qty") else Decimal("1.00")
                    unit_price = Decimal(groups["unit"].replace(",", ".")) if groups.get("unit") else None

                    items.append(
                        LineItem(
                            description=desc,
                            quantity=qty,
                            unit_price=unit_price,
                            line_total=total_amount,
                            confidence=0.60,
                            evidence=line,
                        )
                    )
                except (InvalidOperation, ValueError):
                    continue

        return items

    @staticmethod
    def _find_first(lines: List[str], patterns: List[str]) -> Tuple[Optional[str], Optional[str]]:
        for line in lines:
            for pattern in patterns:
                match = re.search(pattern, line)
                if match:
                    return match.group(1).strip(), line
        return None, None

    @staticmethod
    def _find_address(lines: List[str], merchant_name: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
        address_indicators = ["street", "st.", "road", "rd.", "ave", "avenue", "lane", "blvd", "box", "po box", "zip"]
        for line in lines[1:8]:
            if line == merchant_name:
                continue
            lower = line.lower()
            if any(ind in lower for ind in address_indicators) or re.search(r"\b\d{5}(?:-\d{4})?\b", line):
                return line, line
        return None, None

    @staticmethod
    def _detect_currency(text: str) -> str:
        if "$" in text or "USD" in text:
            return "USD"
        if "€" in text or "EUR" in text:
            return "EUR"
        if "£" in text or "GBP" in text:
            return "GBP"
        if "Rs" in text or "NPR" in text:
            return "NPR"
        if "INR" in text:
            return "INR"
        if "CAD" in text:
            return "CAD"
        if "AUD" in text:
            return "AUD"
        return "USD"

    @classmethod
    def _find_amount_by_keyword(
        cls, lines: List[str], keywords: List[str], from_bottom: bool = False
    ) -> Tuple[Optional[Decimal], Optional[str]]:
        target_lines = list(reversed(lines)) if from_bottom else lines
        # Pattern for numeric amount with optional currency symbol
        amount_regex = re.compile(r"(?:[\$€£Rs\.\s])?(\d{1,6}(?:[.,]\d{2}))(?!\d)")

        for line in target_lines:
            lower = line.lower()
            for kw in keywords:
                # Check for keyword boundary
                if re.search(rf"\b{re.escape(kw)}\b", lower):
                    matches = amount_regex.findall(line)
                    if matches:
                        try:
                            # Usually the last matched number on the keyword line is the amount
                            val_str = matches[-1].replace(",", ".")
                            return Decimal(val_str), line
                        except (InvalidOperation, ValueError):
                            continue
        return None, None

    @staticmethod
    def _find_largest_amount(lines: List[str]) -> Tuple[Optional[Decimal], Optional[str]]:
        amount_regex = re.compile(r"\b(\d{1,6}(?:[.,]\d{2}))\b")
        largest: Optional[Decimal] = None
        evidence: Optional[str] = None

        for line in lines:
            matches = amount_regex.findall(line)
            for m in matches:
                try:
                    val = Decimal(m.replace(",", "."))
                    if largest is None or val > largest:
                        largest = val
                        evidence = line
                except (InvalidOperation, ValueError):
                    continue
        return largest, evidence
