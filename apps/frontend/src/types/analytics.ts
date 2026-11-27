export interface CurrencyOverviewMetrics {
  currency: string;
  total_approved_expenses: string;
  approved_receipt_count: number;
  average_approved_amount: string;
  current_month_spending: string;
  previous_month_spending: string;
  mom_change_amount: string;
  mom_change_percentage: string | null;
}

export interface AnalyticsOverviewResponse {
  primary_currency: string;
  available_currencies: string[];
  total_approved_expenses: string;
  approved_receipt_count: number;
  total_approved_count_all_currencies: number;
  average_approved_amount: string;
  pending_review_count: number;
  rejected_count: number;
  current_month_spending: string;
  previous_month_spending: string;
  mom_change_amount: string;
  mom_change_percentage: string | null;
  by_currency: CurrencyOverviewMetrics[];
}

export interface MonthlySpendingPoint {
  month: string;
  label: string;
  currency: string;
  total_amount: string;
  receipt_count: number;
}

export interface MonthlySpendingResponse {
  currency: string;
  start_month: string;
  end_month: string;
  total_in_range: string;
  items: MonthlySpendingPoint[];
  by_currency: Record<string, MonthlySpendingPoint[]>;
}

export interface CategoryBreakdownItem {
  category_name: string;
  category_slug: string;
  color: string;
  currency: string;
  total_amount: string;
  receipt_count: number;
  percentage: string;
}

export interface CategoryBreakdownResponse {
  currency: string;
  total_spending: string;
  items: CategoryBreakdownItem[];
  by_currency: Record<string, CategoryBreakdownItem[]>;
}

export interface TopMerchantItem {
  merchant_name: string;
  currency: string;
  total_amount: string;
  receipt_count: number;
  average_amount: string;
  percentage_of_currency_total: string;
}

export interface TopMerchantsResponse {
  currency: string;
  limit: number;
  items: TopMerchantItem[];
  by_currency: Record<string, TopMerchantItem[]>;
}

export interface RecentExpenseItem {
  receipt_id: string;
  merchant_name: string;
  transaction_date: string | null;
  effective_date: string;
  total_amount: string;
  currency: string;
  category_name: string;
  category_slug: string;
  category_color: string;
  is_corrected: boolean;
  created_at: string;
}

export interface RecentExpensesResponse {
  total: number;
  limit: number;
  offset: number;
  items: RecentExpenseItem[];
}

export interface SpendingTrendPoint {
  period: string;
  period_start: string;
  currency: string;
  total_amount: string;
  receipt_count: number;
}

export interface SpendingTrendsResponse {
  currency: string;
  granularity: "daily" | "weekly" | "monthly";
  start_date: string;
  end_date: string;
  total_in_period: string;
  items: SpendingTrendPoint[];
}
