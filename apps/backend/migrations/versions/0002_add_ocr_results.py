"""Add ocr_results table for word boxes and structured OCR payloads

Revision ID: 0002_add_ocr_results
Revises: 0001_initial_schema
Create Date: 2026-11-27 13:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_add_ocr_results"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ocr_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engine_name", sa.String(length=50), nullable=False),
        sa.Column("language", sa.String(length=20), nullable=False, server_default="eng"),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("average_confidence", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("full_text", sa.Text(), nullable=False),
        sa.Column("words_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
            name=op.f("fk_ocr_results_receipt_id_receipts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ocr_results")),
    )
    op.create_index(op.f("ix_ocr_results_id"), "ocr_results", ["id"], unique=False)
    op.create_index(op.f("ix_ocr_results_receipt_id"), "ocr_results", ["receipt_id"], unique=True)


def downgrade() -> None:
    op.drop_table("ocr_results")
