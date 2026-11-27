"""Duplicate detection service implementing exact SHA-256, perceptual hash, and metadata matching."""

from decimal import Decimal
import io
from typing import List, Optional
import uuid
from PIL import Image
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.receipt import Receipt, ReceiptFile


class DuplicateCandidate(BaseModel):
    """Candidate duplicate receipt match with similarity metrics."""
    conflicting_receipt_id: uuid.UUID
    match_type: str  # EXACT_FILE, PERCEPTUAL_SIMILARITY, METADATA_MATCH
    similarity_score: float  # 0.0 to 1.0
    details: str
    merchant_name: Optional[str] = None
    transaction_date: Optional[str] = None
    total_amount: Optional[Decimal] = None


def compute_dhash(image_bytes: bytes, hash_size: int = 8) -> str:
    """Computes a 64-bit difference hash (dHash) for perceptual image similarity."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("L")
        # Resize to (width + 1, height) so we can compare adjacent horizontal pixels
        img = img.resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = list(img.getdata())

        difference = []
        for row in range(hash_size):
            row_start = row * (hash_size + 1)
            for col in range(hash_size):
                p_left = pixels[row_start + col]
                p_right = pixels[row_start + col + 1]
                difference.append(1 if p_left > p_right else 0)

        # Convert bit array to 16-character hex string
        decimal_val = 0
        for bit in difference:
            decimal_val = (decimal_val << 1) | bit
        return f"{decimal_val:016x}"
    except Exception:
        return ""


def hamming_distance(hash1: str, hash2: str) -> int:
    """Calculates the bitwise Hamming distance between two hex hashes."""
    if not hash1 or not hash2 or len(hash1) != len(hash2):
        return 64
    try:
        val1 = int(hash1, 16)
        val2 = int(hash2, 16)
        return bin(val1 ^ val2).count("1")
    except ValueError:
        return 64


class DuplicateDetectionService:
    """Identifies duplicate receipt candidates without destructive operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def find_duplicates(
        self,
        receipt_id: uuid.UUID,
        user_id: Optional[uuid.UUID] = None,
    ) -> List[DuplicateCandidate]:
        """Scans for potential duplicate candidates strictly within the authenticated user's receipts."""
        # 1. Fetch target receipt and its file scoped to user
        query = (
            select(Receipt)
            .where(Receipt.id == receipt_id)
            .options(selectinload(Receipt.files))
        )
        if user_id:
            query = query.where(Receipt.user_id == user_id)

        res = await self.db.execute(query)
        target = res.scalar_one_or_none()
        if not target or not target.files:
            return []

        owner_id = target.user_id
        target_file = target.files[0]
        target_sha256 = target_file.file_hash_sha256
        target_phash = target_file.perceptual_hash

        candidates: List[DuplicateCandidate] = []
        seen_ids: set[uuid.UUID] = set()

        # 2. Check for exact SHA-256 match within the SAME user's receipts
        sha_stmt = (
            select(ReceiptFile)
            .join(ReceiptFile.receipt)
            .where(
                ReceiptFile.file_hash_sha256 == target_sha256,
                ReceiptFile.receipt_id != receipt_id,
                Receipt.user_id == owner_id,
            )
            .options(selectinload(ReceiptFile.receipt))
        )
        sha_matches = (await self.db.execute(sha_stmt)).scalars().all()
        for match in sha_matches:
            if match.receipt_id not in seen_ids:
                seen_ids.add(match.receipt_id)
                r = match.receipt
                candidates.append(
                    DuplicateCandidate(
                        conflicting_receipt_id=match.receipt_id,
                        match_type="EXACT_FILE",
                        similarity_score=1.0,
                        details=f"Identical file upload detected (SHA-256: {target_sha256[:12]}...)",
                        merchant_name=r.merchant_name if r else None,
                        transaction_date=str(r.transaction_date) if r and r.transaction_date else None,
                        total_amount=r.total_amount if r else None,
                    )
                )

        # 3. Check for Perceptual Hash similarity within the SAME user's receipts
        if target_phash:
            phash_stmt = (
                select(ReceiptFile)
                .join(ReceiptFile.receipt)
                .where(
                    ReceiptFile.receipt_id != receipt_id,
                    ReceiptFile.perceptual_hash.isnot(None),
                    Receipt.user_id == owner_id,
                )
                .options(selectinload(ReceiptFile.receipt))
            )
            phash_candidates = (await self.db.execute(phash_stmt)).scalars().all()
            for p_file in phash_candidates:
                if p_file.receipt_id in seen_ids or not p_file.perceptual_hash:
                    continue
                dist = hamming_distance(target_phash, p_file.perceptual_hash)
                # Hamming distance <= 10 means >= 84% perceptual image match
                if dist <= 10:
                    sim = round(1.0 - (dist / 64.0), 2)
                    seen_ids.add(p_file.receipt_id)
                    r = p_file.receipt
                    candidates.append(
                        DuplicateCandidate(
                            conflicting_receipt_id=p_file.receipt_id,
                            match_type="PERCEPTUAL_SIMILARITY",
                            similarity_score=sim,
                            details=f"Visually similar receipt image (Hamming distance {dist}/64)",
                            merchant_name=r.merchant_name if r else None,
                            transaction_date=str(r.transaction_date) if r and r.transaction_date else None,
                            total_amount=r.total_amount if r else None,
                        )
                    )

        # 4. Check for Metadata Match within the SAME user's receipts
        if target.merchant_name and target.transaction_date and target.total_amount:
            meta_stmt = (
                select(Receipt)
                .where(
                    Receipt.id != receipt_id,
                    Receipt.user_id == owner_id,
                    Receipt.merchant_name.ilike(f"%{target.merchant_name.strip()}%"),
                    Receipt.transaction_date == target.transaction_date,
                )
            )
            meta_results = (await self.db.execute(meta_stmt)).scalars().all()
            for r in meta_results:
                if r.id in seen_ids or r.total_amount is None:
                    continue
                # Compare amounts within 0.02
                if abs(r.total_amount - target.total_amount) <= Decimal("0.02"):
                    seen_ids.add(r.id)
                    candidates.append(
                        DuplicateCandidate(
                            conflicting_receipt_id=r.id,
                            match_type="METADATA_MATCH",
                            similarity_score=0.90,
                            details=f"Matching merchant ('{r.merchant_name}'), date ({r.transaction_date}), and total (${r.total_amount})",
                            merchant_name=r.merchant_name,
                            transaction_date=str(r.transaction_date),
                            total_amount=r.total_amount,
                        )
                    )

        return candidates
