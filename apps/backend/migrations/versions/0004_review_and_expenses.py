"""Add human review, field corrections, audit trail, and expense categories

Revision ID: 0004_human_review_and_expense_management
Revises: 0003_add_receipt_extractions
Create Date: 2026-11-27 16:30:00.000000

"""
from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_review_and_expenses"
down_revision: Union[str, None] = "0003_add_receipt_extractions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_CATEGORIES = [
    {"name": "Groceries", "slug": "groceries", "description": "Supermarkets, grocery stores, food supplies", "color": "#10B981", "icon": "shopping-cart"},
    {"name": "Food and dining", "slug": "food-and-dining", "description": "Restaurants, cafes, bars, food delivery", "color": "#F59E0B", "icon": "utensils"},
    {"name": "Transportation", "slug": "transportation", "description": "Fuel, public transit, rideshare, parking", "color": "#3B82F6", "icon": "car"},
    {"name": "Healthcare", "slug": "healthcare", "description": "Pharmacies, doctors, medical supplies", "color": "#EF4444", "icon": "heart-pulse"},
    {"name": "Shopping", "slug": "shopping", "description": "Clothing, electronics, household goods", "color": "#EC4899", "icon": "bag"},
    {"name": "Utilities", "slug": "utilities", "description": "Electricity, water, gas, internet, phone", "color": "#8B5CF6", "icon": "zap"},
    {"name": "Travel", "slug": "travel", "description": "Hotels, flights, car rentals, lodging", "color": "#06B6D4", "icon": "plane"},
    {"name": "Education", "slug": "education", "description": "Tuition, courses, books, training", "color": "#6366F1", "icon": "book-open"},
    {"name": "Entertainment", "slug": "entertainment", "description": "Movies, events, streaming, games", "color": "#F97316", "icon": "film"},
    {"name": "Other", "slug": "other", "description": "Miscellaneous or unclassified expenses", "color": "#64748B", "icon": "more-horizontal"},
]


def upgrade() -> None:
    # 1. Update processing_status_enum to include 'approved' and 'rejected'
    conn = op.get_bind()
    conn.execute(sa.text("ALTER TYPE processing_status_enum ADD VALUE IF NOT EXISTS 'approved'"))
    conn.execute(sa.text("ALTER TYPE processing_status_enum ADD VALUE IF NOT EXISTS 'rejected'"))

    # 2. Create expense_categories table
    op.create_table(
        "expense_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("color", sa.String(length=20), nullable=False, server_default="#6366F1"),
        sa.Column("icon", sa.String(length=50), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expense_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_expense_categories_name")),
    )
    op.create_index(op.f("ix_expense_categories_id"), "expense_categories", ["id"], unique=False)
    op.create_index(op.f("ix_expense_categories_slug"), "expense_categories", ["slug"], unique=True)

    # Seed default expense categories
    categories_table = sa.table(
        "expense_categories",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("slug", sa.String),
        sa.column("description", sa.String),
        sa.column("color", sa.String),
        sa.column("icon", sa.String),
        sa.column("is_system", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    for cat in DEFAULT_CATEGORIES:
        op.bulk_insert(
            categories_table,
            [
                {
                    "id": uuid.uuid4(),
                    "name": cat["name"],
                    "slug": cat["slug"],
                    "description": cat["description"],
                    "color": cat["color"],
                    "icon": cat["icon"],
                    "is_system": True,
                    "created_at": now,
                    "updated_at": now,
                }
            ],
        )

    # 3. Add category_id to receipts table
    op.add_column("receipts", sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index(op.f("ix_receipts_category_id"), "receipts", ["category_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_receipts_category_id_expense_categories"),
        "receipts",
        "expense_categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # 4. Create receipt_corrections table
    op.create_table(
        "receipt_corrections",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("merchant_name", sa.String(length=255), nullable=True),
        sa.Column("merchant_address", sa.String(length=500), nullable=True),
        sa.Column("transaction_date", sa.Date(), nullable=True),
        sa.Column("transaction_time", sa.Time(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("receipt_number", sa.String(length=100), nullable=True),
        sa.Column("payment_method", sa.String(length=50), nullable=True),
        sa.Column("subtotal", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("tax", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("discount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("tip", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_items_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("validation_results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
            name=op.f("fk_receipt_corrections_receipt_id_receipts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_receipt_corrections_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_corrections")),
    )
    op.create_index(op.f("ix_receipt_corrections_id"), "receipt_corrections", ["id"], unique=False)
    op.create_index(op.f("ix_receipt_corrections_receipt_id"), "receipt_corrections", ["receipt_id"], unique=False)

    # 5. Create receipt_audit_logs table
    op.create_table(
        "receipt_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("field_name", sa.String(length=100), nullable=True),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["receipt_id"],
            ["receipts.id"],
            name=op.f("fk_receipt_audit_logs_receipt_id_receipts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_receipt_audit_logs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_audit_logs")),
    )
    op.create_index(op.f("ix_receipt_audit_logs_id"), "receipt_audit_logs", ["id"], unique=False)
    op.create_index(op.f("ix_receipt_audit_logs_receipt_id"), "receipt_audit_logs", ["receipt_id"], unique=False)


def downgrade() -> None:
    op.drop_table("receipt_audit_logs")
    op.drop_table("receipt_corrections")
    op.drop_constraint(op.f("fk_receipts_category_id_expense_categories"), "receipts", type_="foreignkey")
    op.drop_index(op.f("ix_receipts_category_id"), table_name="receipts")
    op.drop_column("receipts", "category_id")
    op.drop_table("expense_categories")
