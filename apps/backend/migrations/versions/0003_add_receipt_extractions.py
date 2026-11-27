"""Add receipt_extractions table for structured AI and fallback extraction

Revision ID: 0003_add_receipt_extractions
Revises: 0002_add_ocr_results
Create Date: 2026-11-27 16:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_add_receipt_extractions"
down_revision: Union[str, None] = "0002_add_ocr_results"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "receipt_extractions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extractor_name", sa.String(length=64), nullable=False),
        sa.Column("is_fallback", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("merchant_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("transaction_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("financial_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("line_items_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("validation_results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("overall_confidence", sa.Numeric(precision=5, scale=4), nullable=False, server_default="0.0000"),
        sa.Column("raw_response", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
            name=op.f("fk_receipt_extractions_receipt_id_receipts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_extractions")),
    )
    op.create_index(op.f("ix_receipt_extractions_id"), "receipt_extractions", ["id"], unique=False)
    op.create_index(op.f("ix_receipt_extractions_receipt_id"), "receipt_extractions", ["receipt_id"], unique=True)


def downgrade() -> None:
    op.drop_table("receipt_extractions")
