import React, { useState, useEffect, useCallback } from "react";
import {
  TrendingUp,
  TrendingDown,
  DollarSign,
  CheckCircle2,
  Clock,
  XCircle,
  Download,
  FileSpreadsheet,
  FileJson,
  Filter,
  RotateCcw,
  RefreshCw,
  AlertCircle,
  ChevronRight,
  Store,
  PieChart,
  BarChart3,
  Calendar,
  Coins,
} from "lucide-react";
import { Category } from "../types/receipt";
import {
  AnalyticsOverviewResponse,
  CategoryBreakdownResponse,
  MonthlySpendingResponse,
  RecentExpensesResponse,
  SpendingTrendsResponse,
  TopMerchantsResponse,
} from "../types/analytics";
import { useAuth } from "../context/AuthContext";

interface Props {
  categories: Category[];
  onSelectReceipt: (receiptId: string) => void;
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: "$",
  EUR: "€",
  GBP: "£",
  INR: "₹",
  NPR: "NPR ",
  JPY: "¥",
  CAD: "CA$",
  AUD: "A$",
};

export function formatMoney(amountStr: string | number | null | undefined, currency: string = "USD"): string {
  if (amountStr === null || amountStr === undefined || amountStr === "") {
    return `${CURRENCY_SYMBOLS[currency] || `${currency} `}0.00`;
  }
  const str = String(amountStr);
  const parts = str.split(".");
  const intPart = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const decPart = (parts[1] || "00").padEnd(2, "0").slice(0, 2);
  const prefix = CURRENCY_SYMBOLS[currency] || `${currency} `;
  return `${prefix}${intPart}.${decPart}`;
}

export const AnalyticsDashboard: React.FC<Props> = ({ categories, onSelectReceipt }) => {
  const { authFetch } = useAuth();

  // Filter states
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [selectedCurrency, setSelectedCurrency] = useState<string>("");
  const [trendGranularity, setTrendGranularity] = useState<"daily" | "weekly" | "monthly">("monthly");

  // Data states
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [monthlySpending, setMonthlySpending] = useState<MonthlySpendingResponse | null>(null);
  const [categoryBreakdown, setCategoryBreakdown] = useState<CategoryBreakdownResponse | null>(null);
  const [topMerchants, setTopMerchants] = useState<TopMerchantsResponse | null>(null);
  const [recentExpenses, setRecentExpenses] = useState<RecentExpensesResponse | null>(null);
  const [spendingTrends, setSpendingTrends] = useState<SpendingTrendsResponse | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [exportingType, setExportingType] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const buildFilterQuery = useCallback(
    (extraParams?: Record<string, string>) => {
      const params = new URLSearchParams();
      if (startDate) params.set("start_date", startDate);
      if (endDate) params.set("end_date", endDate);
      if (selectedCategory && selectedCategory !== "all") {
        params.set("category", selectedCategory);
      }
      if (selectedCurrency) {
        params.set("currency", selectedCurrency);
      }
      if (extraParams) {
        Object.entries(extraParams).forEach(([k, v]) => {
          if (v) params.set(k, v);
        });
      }
      const qs = params.toString();
      return qs ? `?${qs}` : "";
    },
    [startDate, endDate, selectedCategory, selectedCurrency]
  );

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const baseQs = buildFilterQuery();
      const trendsQs = buildFilterQuery({ granularity: trendGranularity });
      const recentQs = buildFilterQuery({ limit: "10", offset: "0" });
      const merchantsQs = buildFilterQuery({ limit: "8" });

      const [ovRes, moRes, catRes, merRes, recRes, trRes] = await Promise.all([
        authFetch(`http://localhost:8001/api/v1/analytics/overview${baseQs}`),
        authFetch(`http://localhost:8001/api/v1/analytics/monthly-spending${baseQs}`),
        authFetch(`http://localhost:8001/api/v1/analytics/category-breakdown${baseQs}`),
        authFetch(`http://localhost:8001/api/v1/analytics/top-merchants${merchantsQs}`),
        authFetch(`http://localhost:8001/api/v1/analytics/recent-expenses${recentQs}`),
        authFetch(`http://localhost:8001/api/v1/analytics/spending-trends${trendsQs}`),
      ]);

      if (!ovRes.ok || !moRes.ok || !catRes.ok || !merRes.ok || !recRes.ok || !trRes.ok) {
        throw new Error("Failed to load one or more analytics endpoints from server.");
      }

      const [ovData, moData, catData, merData, recData, trData] = await Promise.all([
        ovRes.json(),
        moRes.json(),
        catRes.json(),
        merRes.json(),
        recRes.json(),
        trRes.json(),
      ]);

      setOverview(ovData);
      setMonthlySpending(moData);
      setCategoryBreakdown(catData);
      setTopMerchants(merData);
      setRecentExpenses(recData);
      setSpendingTrends(trData);
    } catch (err: any) {
      setError(err.message || "Error fetching analytics data.");
    } finally {
      setLoading(false);
    }
  }, [authFetch, buildFilterQuery, trendGranularity]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const handleResetFilters = () => {
    setStartDate("");
    setEndDate("");
    setSelectedCategory("all");
    setSelectedCurrency("");
  };

  const handleDownloadExport = async (
    endpoint: "receipts.csv" | "receipts.json" | "summary.csv",
    defaultFilename: string
  ) => {
    setExportingType(endpoint);
    setExportError(null);
    try {
      const qs = buildFilterQuery();
      const res = await authFetch(`http://localhost:8001/api/v1/exports/${endpoint}${qs}`);
      if (!res.ok) {
        throw new Error(`Export failed with HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = defaultFilename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err: any) {
      setExportError(err.message || "Failed to download export");
    } finally {
      setExportingType(null);
    }
  };

  const activeCurrency = overview?.primary_currency || selectedCurrency || "USD";
  const hasActiveFilters = Boolean(
    startDate || endDate || (selectedCategory && selectedCategory !== "all") || selectedCurrency
  );

  // Compute max monthly bar height using safe numeric conversion for visual scaling only
  const monthlyPoints = monthlySpending?.items || [];
  const maxMonthlyVal = Math.max(
    ...monthlyPoints.map((p) => parseFloat(p.total_amount) || 0),
    1
  );

  const trendPoints = spendingTrends?.items || [];
  const maxTrendVal = Math.max(
    ...trendPoints.map((p) => parseFloat(p.total_amount) || 0),
    1
  );

  const catItems = categoryBreakdown?.items || [];
  const merchantItems = topMerchants?.items || [];
  const maxMerchantVal = Math.max(
    ...merchantItems.map((m) => parseFloat(m.total_amount) || 0),
    1
  );

  return (
    <div className="space-y-6">
      {/* Top Header & Export Toolbar */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <h2 className="text-xl font-bold text-slate-900 tracking-tight">
              Financial Intelligence & Expense Analytics
            </h2>
            <span className="text-xs font-mono font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2 py-0.5 rounded-md">
              {activeCurrency}
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Authoritative Decimal-precision reporting across approved expenses, human corrections, and categories.
          </p>
        </div>

        {/* Export Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => handleDownloadExport("receipts.csv", "receiptiq_receipts_export.csv")}
            disabled={exportingType !== null}
            className="inline-flex items-center space-x-1.5 text-xs font-semibold bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white px-3.5 py-2 rounded-lg transition shadow-xs"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
            <span>{exportingType === "receipts.csv" ? "Exporting..." : "Export Receipts CSV"}</span>
          </button>

          <button
            onClick={() => handleDownloadExport("receipts.json", "receiptiq_receipts_export.json")}
            disabled={exportingType !== null}
            className="inline-flex items-center space-x-1.5 text-xs font-semibold bg-white hover:bg-slate-50 disabled:opacity-50 text-slate-700 border border-slate-200 px-3.5 py-2 rounded-lg transition shadow-xs"
          >
            <FileJson className="w-3.5 h-3.5 text-indigo-600" />
            <span>{exportingType === "receipts.json" ? "Exporting..." : "Export JSON"}</span>
          </button>

          <button
            onClick={() => handleDownloadExport("summary.csv", "receiptiq_expense_summary.csv")}
            disabled={exportingType !== null}
            className="inline-flex items-center space-x-1.5 text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white px-3.5 py-2 rounded-lg transition shadow-xs"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{exportingType === "summary.csv" ? "Exporting..." : "Summary CSV"}</span>
          </button>
        </div>
      </div>

      {exportError && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-xl text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{exportError}</span>
          </div>
          <button onClick={() => setExportError(null)} className="font-bold text-rose-600 hover:text-rose-900">
            ×
          </button>
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
        <div className="flex flex-col md:flex-row items-stretch md:items-end justify-between gap-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 flex-1">
            {/* Start Date */}
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">
                From Date
              </label>
              <div className="relative">
                <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                <input
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  aria-label="Filter Start Date"
                  className="w-full text-xs pl-8 pr-2.5 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
            </div>

            {/* End Date */}
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">
                To Date
              </label>
              <div className="relative">
                <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  aria-label="Filter End Date"
                  className="w-full text-xs pl-8 pr-2.5 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
            </div>

            {/* Category Filter */}
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">
                Expense Category
              </label>
              <div className="relative">
                <Filter className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                <select
                  value={selectedCategory}
                  onChange={(e) => setSelectedCategory(e.target.value)}
                  aria-label="Filter Expense Category"
                  className="w-full text-xs pl-8 pr-2.5 py-2 border border-slate-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500"
                >
                  <option value="all">All Categories</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.slug}>
                      {c.name}
                    </option>
                  ))}
                  <option value="uncategorized">Uncategorized</option>
                </select>
              </div>
            </div>

            {/* Currency Selector */}
            <div>
              <label className="block text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-1">
                Currency Isolation
              </label>
              <div className="relative">
                <Coins className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                <select
                  value={selectedCurrency || activeCurrency}
                  onChange={(e) => setSelectedCurrency(e.target.value)}
                  aria-label="Select Currency"
                  className="w-full text-xs pl-8 pr-2.5 py-2 border border-slate-200 rounded-lg bg-white font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                >
                  {(overview?.available_currencies?.length
                    ? overview.available_currencies
                    : ["USD"]
                  ).map((curr) => (
                    <option key={curr} value={curr}>
                      {curr} ({CURRENCY_SYMBOLS[curr]?.trim() || curr})
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex items-center space-x-2">
            {hasActiveFilters && (
              <button
                onClick={handleResetFilters}
                className="inline-flex items-center space-x-1 text-xs font-medium text-slate-600 hover:text-slate-900 bg-slate-100 hover:bg-slate-200 px-3 py-2 rounded-lg transition"
                title="Reset all active filters"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset</span>
              </button>
            )}
            <button
              onClick={loadAnalytics}
              disabled={loading}
              className="inline-flex items-center space-x-1 text-xs font-medium text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 px-3 py-2 rounded-lg transition"
              title="Refresh analytics"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {/* Multi-currency notice when tenant has multiple currencies */}
        {overview && overview.by_currency.length > 1 && (
          <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span className="font-medium">
              Multi-Currency Ledger Active — currencies are isolated to prevent invalid cross-currency summation:
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              {overview.by_currency.map((m) => (
                <button
                  key={m.currency}
                  onClick={() => setSelectedCurrency(m.currency)}
                  className={`px-2.5 py-1 rounded-md font-mono text-[11px] font-semibold transition border ${
                    m.currency === activeCurrency
                      ? "bg-emerald-600 text-white border-emerald-600"
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {m.currency}: {formatMoney(m.total_approved_expenses, m.currency)} ({m.approved_receipt_count})
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Loading & Error states */}
      {loading && !overview ? (
        <div className="bg-white border border-slate-200 rounded-xl p-16 flex flex-col items-center justify-center text-slate-500">
          <RefreshCw className="w-8 h-8 animate-spin text-emerald-600 mb-3" />
          <p className="text-sm font-medium">Aggregating financial ledger & analytics...</p>
        </div>
      ) : error ? (
        <div className="bg-white border border-rose-200 rounded-xl p-8 text-center space-y-3">
          <AlertCircle className="w-8 h-8 text-rose-600 mx-auto" />
          <p className="text-sm font-semibold text-rose-700">{error}</p>
          <button
            onClick={loadAnalytics}
            className="inline-flex items-center space-x-1.5 text-xs font-semibold bg-slate-900 text-white px-4 py-2 rounded-lg"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      ) : overview ? (
        <>
          {/* SECTION A: 6 Overview Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            {/* 1. Total Approved Spending */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Approved Spend
                </span>
                <div className="p-1.5 bg-emerald-50 text-emerald-600 rounded-lg">
                  <DollarSign className="w-4 h-4" />
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900 truncate">
                {formatMoney(overview.total_approved_expenses, activeCurrency)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                Verified in <span className="font-semibold text-slate-700">{activeCurrency}</span>
              </p>
            </div>

            {/* 2. Approved Receipts */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Approved Receipts
                </span>
                <div className="p-1.5 bg-blue-50 text-blue-600 rounded-lg">
                  <CheckCircle2 className="w-4 h-4" />
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900">
                {overview.approved_receipt_count}
              </p>
              <p className="text-[11px] text-slate-500 mt-1 flex items-center justify-between">
                <span>Total approved: {overview.total_approved_count_all_currencies}</span>
                {overview.rejected_count > 0 && (
                  <span className="text-rose-600 font-medium inline-flex items-center space-x-0.5">
                    <XCircle className="w-3 h-3 mr-0.5" />
                    {overview.rejected_count} rej
                  </span>
                )}
              </p>
            </div>

            {/* 3. Average Receipt Value */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Average Receipt
                </span>
                <div className="p-1.5 bg-indigo-50 text-indigo-600 rounded-lg">
                  <BarChart3 className="w-4 h-4" />
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900 truncate">
                {formatMoney(overview.average_approved_amount, activeCurrency)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                Per approved transaction
              </p>
            </div>

            {/* 4. Pending Reviews */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Pending Review
                </span>
                <div className="p-1.5 bg-amber-50 text-amber-600 rounded-lg">
                  <Clock className="w-4 h-4" />
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900">
                {overview.pending_review_count}
              </p>
              <p className="text-[11px] text-slate-500 mt-1">
                Excluded from approved totals
              </p>
            </div>

            {/* 5. Current-Month Spending */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Current Month
                </span>
                <div className="p-1.5 bg-teal-50 text-teal-600 rounded-lg">
                  <Calendar className="w-4 h-4" />
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900 truncate">
                {formatMoney(overview.current_month_spending, activeCurrency)}
              </p>
              <p className="text-[11px] text-slate-500 mt-1 truncate">
                Prev: {formatMoney(overview.previous_month_spending, activeCurrency)}
              </p>
            </div>

            {/* 6. Month-over-Month Change */}
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs">
              <div className="flex items-center justify-between text-slate-400 mb-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  MoM Change
                </span>
                <div
                  className={`p-1.5 rounded-lg ${
                    parseFloat(overview.mom_change_amount) >= 0
                      ? "bg-emerald-50 text-emerald-600"
                      : "bg-sky-50 text-sky-600"
                  }`}
                >
                  {parseFloat(overview.mom_change_amount) >= 0 ? (
                    <TrendingUp className="w-4 h-4" />
                  ) : (
                    <TrendingDown className="w-4 h-4" />
                  )}
                </div>
              </div>
              <p className="text-xl font-bold font-mono text-slate-900 truncate">
                {parseFloat(overview.mom_change_amount) > 0 ? "+" : ""}
                {formatMoney(overview.mom_change_amount, activeCurrency)}
              </p>
              <p className="text-[11px] mt-1">
                {overview.mom_change_percentage !== null ? (
                  <span
                    className={`font-semibold ${
                      parseFloat(overview.mom_change_percentage) > 0
                        ? "text-amber-700"
                        : "text-emerald-700"
                    }`}
                  >
                    {parseFloat(overview.mom_change_percentage) > 0 ? "+" : ""}
                    {overview.mom_change_percentage}% vs prev month
                  </span>
                ) : (
                  <span className="text-slate-400">No prior month baseline</span>
                )}
              </p>
            </div>
          </div>

          {/* SECTION B: Spending Charts Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* 1. Monthly Spending Trend & Granular Series (7 cols) */}
            <div className="lg:col-span-7 bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col justify-between">
              <div>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-4 border-b border-slate-100">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                      <BarChart3 className="w-4 h-4 text-emerald-600" />
                      <span>Monthly Spending Trend ({activeCurrency})</span>
                    </h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Includes zero-spending calendar months ({monthlySpending?.start_month} to{" "}
                      {monthlySpending?.end_month})
                    </p>
                  </div>
                  <div className="text-right">
                    <span className="text-[11px] text-slate-400 block">Period Total</span>
                    <span className="text-sm font-bold font-mono text-slate-900">
                      {formatMoney(monthlySpending?.total_in_range, activeCurrency)}
                    </span>
                  </div>
                </div>

                {/* Bar Chart Canvas */}
                {monthlyPoints.length === 0 ? (
                  <div className="py-12 text-center text-xs text-slate-400">
                    No monthly data available for the selected range.
                  </div>
                ) : (
                  <div className="pt-6 pb-2">
                    <div className="h-52 flex items-end justify-between gap-2 sm:gap-4 px-2 border-b border-slate-200">
                      {monthlyPoints.map((pt) => {
                        const numVal = parseFloat(pt.total_amount) || 0;
                        const heightPct = numVal > 0 ? Math.max((numVal / maxMonthlyVal) * 100, 6) : 2;
                        return (
                          <div
                            key={pt.month}
                            className="flex-1 flex flex-col items-center group relative h-full justify-end"
                          >
                            {/* Value Label above bar */}
                            <div className="mb-1.5 text-[10px] font-mono font-semibold text-slate-600 truncate max-w-full">
                              {numVal > 0 ? formatMoney(pt.total_amount, activeCurrency) : "0.00"}
                            </div>

                            {/* Bar */}
                            <div
                              style={{ height: `${heightPct}%` }}
                              className={`w-full max-w-[44px] rounded-t-lg transition-all ${
                                numVal > 0
                                  ? "bg-emerald-600 group-hover:bg-emerald-500 shadow-xs"
                                  : "bg-slate-200"
                              }`}
                              title={`${pt.label}: ${formatMoney(pt.total_amount, activeCurrency)} (${pt.receipt_count} receipts)`}
                            />
                          </div>
                        );
                      })}
                    </div>

                    {/* X-axis Labels */}
                    <div className="flex items-center justify-between gap-2 sm:gap-4 px-2 pt-2">
                      {monthlyPoints.map((pt) => (
                        <div key={pt.month} className="flex-1 text-center">
                          <span className="text-[11px] font-medium text-slate-600 block truncate">
                            {pt.label}
                          </span>
                          <span className="text-[10px] text-slate-400 block">
                            {pt.receipt_count} {pt.receipt_count === 1 ? "rcpt" : "rcpts"}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {/* Granular Spending Trends Strip (Daily / Weekly / Monthly) */}
              <div className="mt-5 pt-4 border-t border-slate-100">
                <div className="flex items-center justify-between mb-2.5">
                  <span className="text-xs font-semibold text-slate-700">
                    Granular Spending Series ({spendingTrends?.start_date} → {spendingTrends?.end_date})
                  </span>
                  <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
                    {(["daily", "weekly", "monthly"] as const).map((g) => (
                      <button
                        key={g}
                        onClick={() => setTrendGranularity(g)}
                        className={`px-2.5 py-1 text-[11px] font-semibold rounded-md capitalize transition ${
                          trendGranularity === g
                            ? "bg-white text-slate-900 shadow-xs"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        {g}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="h-14 flex items-end gap-1 bg-slate-50 rounded-lg p-2 border border-slate-100 overflow-x-auto">
                  {trendPoints.map((tp) => {
                    const v = parseFloat(tp.total_amount) || 0;
                    const h = v > 0 ? Math.max((v / maxTrendVal) * 100, 15) : 6;
                    return (
                      <div
                        key={tp.period}
                        style={{ height: `${h}%` }}
                        className={`flex-1 min-w-[6px] rounded-t transition ${
                          v > 0 ? "bg-indigo-500 hover:bg-indigo-600" : "bg-slate-200"
                        }`}
                        title={`${tp.period}: ${formatMoney(tp.total_amount, activeCurrency)} (${tp.receipt_count} receipts)`}
                      />
                    );
                  })}
                </div>
              </div>
            </div>

            {/* 2. Expense Category Distribution (5 cols) */}
            <div className="lg:col-span-5 bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col">
              <div className="pb-4 border-b border-slate-100 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                    <PieChart className="w-4 h-4 text-indigo-600" />
                    <span>Category Distribution ({activeCurrency})</span>
                  </h3>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Share of approved expenses by category
                  </p>
                </div>
                <span className="text-xs font-mono font-bold text-slate-800">
                  {formatMoney(categoryBreakdown?.total_spending, activeCurrency)}
                </span>
              </div>

              {catItems.length === 0 ? (
                <div className="flex-1 flex flex-col items-center justify-center py-12 text-slate-400 text-xs">
                  No approved category spending in this filter window.
                </div>
              ) : (
                <div className="pt-4 space-y-4 flex-1 flex flex-col justify-between">
                  {/* Stacked Horizontal Distribution Bar */}
                  <div>
                    <div className="h-3.5 w-full rounded-full bg-slate-100 overflow-hidden flex">
                      {catItems.map((cat) => (
                        <div
                          key={cat.category_slug}
                          style={{
                            width: `${Math.max(parseFloat(cat.percentage) || 0, 2)}%`,
                            backgroundColor: cat.color || "#6366F1",
                          }}
                          className="h-full first:rounded-l-full last:rounded-r-full transition-all"
                          title={`${cat.category_name}: ${formatMoney(cat.total_amount, activeCurrency)} (${cat.percentage}%)`}
                        />
                      ))}
                    </div>
                  </div>

                  {/* Category List with Amounts & Percentages */}
                  <div className="space-y-3 overflow-y-auto max-h-72 pr-1">
                    {catItems.map((cat) => (
                      <div key={cat.category_slug} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <div className="flex items-center space-x-2 truncate">
                            <span
                              className="w-2.5 h-2.5 rounded-full shrink-0"
                              style={{ backgroundColor: cat.color || "#6366F1" }}
                            />
                            <span className="font-semibold text-slate-800 truncate">
                              {cat.category_name}
                            </span>
                            <span className="text-[10px] text-slate-400">
                              ({cat.receipt_count})
                            </span>
                          </div>
                          <div className="flex items-center space-x-2 shrink-0 font-mono">
                            <span className="font-bold text-slate-900">
                              {formatMoney(cat.total_amount, activeCurrency)}
                            </span>
                            <span className="text-[11px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded w-14 text-right">
                              {cat.percentage}%
                            </span>
                          </div>
                        </div>
                        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="h-full rounded-full"
                            style={{
                              width: `${Math.min(parseFloat(cat.percentage) || 0, 100)}%`,
                              backgroundColor: cat.color || "#6366F1",
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* SECTION C: Top Merchants & Recent Approved Expenses */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Top Merchants (5 cols) */}
            <div className="lg:col-span-5 bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
              <div className="pb-4 border-b border-slate-100 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                    <Store className="w-4 h-4 text-emerald-600" />
                    <span>Top Merchants by Spend ({activeCurrency})</span>
                  </h3>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Highest approved vendor expenditure & transaction volume
                  </p>
                </div>
              </div>

              {merchantItems.length === 0 ? (
                <div className="py-12 text-center text-xs text-slate-400">
                  No approved merchants found for the active filters.
                </div>
              ) : (
                <div className="pt-4 space-y-3.5">
                  {merchantItems.map((m, idx) => {
                    const numAmt = parseFloat(m.total_amount) || 0;
                    const barPct = Math.max((numAmt / maxMerchantVal) * 100, 4);
                    return (
                      <div key={`${m.merchant_name}-${idx}`} className="space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <div className="flex items-center space-x-2 truncate">
                            <span className="w-5 h-5 rounded-full bg-slate-100 text-slate-600 font-mono text-[10px] font-bold flex items-center justify-center shrink-0">
                              {idx + 1}
                            </span>
                            <span className="font-semibold text-slate-900 truncate">
                              {m.merchant_name}
                            </span>
                          </div>
                          <div className="text-right font-mono shrink-0">
                            <span className="font-bold text-slate-900">
                              {formatMoney(m.total_amount, m.currency)}
                            </span>
                          </div>
                        </div>

                        <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                          <div
                            className="bg-emerald-600 h-full rounded-full transition-all"
                            style={{ width: `${barPct}%` }}
                          />
                        </div>

                        <div className="flex items-center justify-between text-[11px] text-slate-500">
                          <span>
                            {m.receipt_count} {m.receipt_count === 1 ? "receipt" : "receipts"} • Avg{" "}
                            <span className="font-mono">{formatMoney(m.average_amount, m.currency)}</span>
                          </span>
                          <span className="font-mono">{m.percentage_of_currency_total}% of total</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Recent Approved Expenses Activity Table (7 cols) */}
            <div className="lg:col-span-7 bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden flex flex-col justify-between">
              <div>
                <div className="p-5 border-b border-slate-100 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">Recent Approved Expenses</h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Authoritative approved records — click any item to inspect review & audit trail
                    </p>
                  </div>
                  <span className="text-xs font-medium text-slate-500">
                    {recentExpenses?.total || 0} total approved
                  </span>
                </div>

                {!recentExpenses || recentExpenses.items.length === 0 ? (
                  <div className="py-12 text-center text-xs text-slate-400">
                    No approved expenses match the active filters.
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50/80 text-slate-600 font-semibold border-b border-slate-200">
                        <tr>
                          <th className="py-3 px-4">Merchant</th>
                          <th className="py-3 px-4">Category</th>
                          <th className="py-3 px-4">Date</th>
                          <th className="py-3 px-4 text-right">Amount</th>
                          <th className="py-3 px-4 text-right">Detail</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {recentExpenses.items.map((item) => (
                          <tr key={item.receipt_id} className="hover:bg-slate-50/70 transition">
                            <td className="py-3 px-4">
                              <div className="flex items-center space-x-1.5">
                                <span className="font-semibold text-slate-900">
                                  {item.merchant_name}
                                </span>
                                {item.is_corrected && (
                                  <span
                                    className="text-[10px] bg-indigo-50 text-indigo-700 border border-indigo-200 px-1.5 py-0.2 rounded font-medium"
                                    title="Human-verified correction applied"
                                  >
                                    Verified
                                  </span>
                                )}
                              </div>
                            </td>
                            <td className="py-3 px-4">
                              <span
                                className="inline-flex items-center space-x-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-700"
                              >
                                <span
                                  className="w-2 h-2 rounded-full"
                                  style={{ backgroundColor: item.category_color || "#6366F1" }}
                                />
                                <span>{item.category_name}</span>
                              </span>
                            </td>
                            <td className="py-3 px-4 text-slate-600 font-mono text-[11px]">
                              {item.effective_date}
                            </td>
                            <td className="py-3 px-4 text-right font-mono font-bold text-slate-900">
                              {formatMoney(item.total_amount, item.currency)}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <button
                                onClick={() => onSelectReceipt(item.receipt_id)}
                                className="inline-flex items-center space-x-1 text-xs font-semibold text-emerald-700 hover:text-emerald-900 bg-emerald-50 hover:bg-emerald-100 px-2.5 py-1 rounded-md transition"
                              >
                                <span>Inspect</span>
                                <ChevronRight className="w-3.5 h-3.5" />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="px-5 py-3 bg-slate-50/60 border-t border-slate-100 text-[11px] text-slate-500 flex items-center justify-between">
                <span>
                  Showing {recentExpenses?.items.length || 0} of {recentExpenses?.total || 0} approved expenses
                </span>
                <span>Decimal-Verified Financial Ledger</span>
              </div>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
};
