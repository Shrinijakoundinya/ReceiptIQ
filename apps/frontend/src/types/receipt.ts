export type ProcessingStatus =
  | "uploaded"
  | "queued"
  | "processing"
  | "needs_review"
  | "completed"
  | "approved"
  | "rejected"
  | "failed";

export interface LineItem {
  description: string;
  quantity: number | string;
  unit_price: number | string | null;
  line_total: number | string;
  confidence?: number;
  evidence?: string | null;
}

export interface ValidationResult {
  is_valid: boolean;
  arithmetic_consistent: boolean;
  line_items_sum: string | null;
  computed_total: string | null;
  discrepancy: string;
  issues: string[];
  warnings: string[];
}

export interface DuplicateCandidate {
  conflicting_receipt_id: string;
  match_type: "EXACT_FILE" | "PERCEPTUAL_SIMILARITY" | "METADATA_MATCH";
  similarity_score: number;
  details: string;
  merchant_name?: string | null;
  transaction_date?: string | null;
  total_amount?: string | number | null;
}

export interface AuditLogEntry {
  id: string;
  receipt_id: string;
  user_id: string;
  action: string;
  field_name?: string | null;
  old_value?: string | null;
  new_value?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  color: string;
  icon?: string | null;
  is_system: boolean;
}

export interface ReceiptReviewSummary {
  receipt_id: string;
  status: ProcessingStatus;
  original_filename: string;
  file_id: string | null;
  file_url: string;
  mime_type: string;
  file_size_bytes: number;
  merchant: {
    name: string | null;
    address: string | null;
    phone?: string | null;
    tax_id?: string | null;
    confidence: number;
    evidence?: string | null;
  };
  transaction: {
    date: string | null;
    time: string | null;
    currency: string;
    receipt_number: string | null;
    payment_method: string | null;
    confidence: number;
  };
  financial: {
    subtotal: string | null;
    tax: string | null;
    discount: string | null;
    tip: string | null;
    total: string;
    confidence: number;
  };
  line_items: LineItem[];
  validation: ValidationResult;
  category: Category | null;
  can_approve: boolean;
  is_corrected: boolean;
  correction_version: number;
  duplicate_candidates: DuplicateCandidate[];
  audit_trail: AuditLogEntry[];
  created_at: string;
  updated_at: string;
}

export interface ReceiptSummaryItem {
  id: string;
  status: ProcessingStatus;
  currency: string;
  merchant_name: string | null;
  merchant_address: string | null;
  transaction_date: string | null;
  total_amount: string | null;
  subtotal: string | null;
  tax: string | null;
  confidence_score: number | null;
  category: string | null;
  created_at: string;
}
