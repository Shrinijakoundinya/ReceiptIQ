import React, { useState, useEffect } from "react";
import {
  Search,
  UploadCloud,
  ChevronRight,
} from "lucide-react";
import { Category, ProcessingStatus, ReceiptSummaryItem } from "../types/receipt";
import { useAuth } from "../context/AuthContext";

interface Props {
  onSelectReceipt: (receiptId: string) => void;
  categories: Category[];
}

export const ReceiptHistory: React.FC<Props> = ({ onSelectReceipt, categories }) => {
  const { authFetch } = useAuth();
  const [receipts, setReceipts] = useState<ReceiptSummaryItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [search, setSearch] = useState<string>("");
  const [selectedStatus, setSelectedStatus] = useState<string>("all");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const fetchReceipts = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.append("limit", "50");
      params.append("offset", "0");
      if (search.trim()) params.append("search", search.trim());
      if (selectedStatus !== "all") params.append("status", selectedStatus);
      if (selectedCategory !== "all") params.append("category", selectedCategory);

      const res = await authFetch(`http://localhost:8001/api/v1/receipts?${params.toString()}`);
      if (!res.ok) throw new Error("Failed to load receipts");
      const data = await res.json();
      setReceipts(data.items);
      setTotal(data.total);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchReceipts();
    }, 250);
    return () => clearTimeout(timer);
  }, [search, selectedStatus, selectedCategory]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setUploadError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);

      // 1. Upload
      const uploadRes = await authFetch("http://localhost:8001/api/v1/receipts/upload", {
        method: "POST",
        body: formData,
      });

      if (!uploadRes.ok) {
        const errJson = await uploadRes.json();
        throw new Error(errJson.detail || "Upload rejected");
      }

      const uploadData = await uploadRes.json();
      const receiptId = uploadData.receipt_id;

      // 2. Trigger OCR processing
      await authFetch(`http://localhost:8001/api/v1/receipts/${receiptId}/process`, {
        method: "POST",
      });

      // 3. Trigger extraction
      await authFetch(`http://localhost:8001/api/v1/receipts/${receiptId}/extract`, {
        method: "POST",
      });

      // Open in review
      onSelectReceipt(receiptId);
    } catch (err: any) {
      setUploadError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const getStatusBadge = (status: ProcessingStatus) => {
    switch (status) {
      case "approved":
        return <span className="px-2 py-0.5 text-[11px] font-semibold rounded-full bg-emerald-100 text-emerald-800">Approved</span>;
      case "rejected":
        return <span className="px-2 py-0.5 text-[11px] font-semibold rounded-full bg-rose-100 text-rose-800">Rejected</span>;
      case "needs_review":
        return <span className="px-2 py-0.5 text-[11px] font-semibold rounded-full bg-amber-100 text-amber-800">Needs Review</span>;
      case "completed":
        return <span className="px-2 py-0.5 text-[11px] font-semibold rounded-full bg-blue-100 text-blue-800">Completed</span>;
      default:
        return <span className="px-2 py-0.5 text-[11px] font-semibold rounded-full bg-slate-100 text-slate-800">{status}</span>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner and Quick Upload Action */}
      <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Receipt Management & Audit History</h2>
          <p className="text-xs text-slate-500 mt-1">
            Review extracted expenses, resolve discrepancies, and maintain compliance records.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <label className="flex items-center space-x-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs px-4 py-2.5 rounded-lg cursor-pointer transition shadow-sm">
            <UploadCloud className="w-4 h-4" />
            <span>{uploading ? "Ingesting & Extracting..." : "Upload Receipt"}</span>
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.pdf"
              className="hidden"
              onChange={handleFileUpload}
              disabled={uploading}
            />
          </label>
        </div>
      </div>

      {uploadError && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 p-3 rounded-lg text-xs flex items-center justify-between">
          <span>{uploadError}</span>
          <button onClick={() => setUploadError(null)} className="text-rose-500 hover:text-rose-800 font-bold">×</button>
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs flex flex-col md:flex-row items-center justify-between gap-3">
        {/* Search */}
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by merchant name..."
            className="w-full text-xs pl-9 pr-3 py-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
        </div>

        {/* Status Filter Buttons */}
        <div className="flex items-center space-x-1 overflow-x-auto w-full md:w-auto">
          {["all", "needs_review", "approved", "rejected", "uploaded"].map((st) => (
            <button
              key={st}
              onClick={() => setSelectedStatus(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition capitalize whitespace-nowrap ${
                selectedStatus === st
                  ? "bg-slate-900 text-white shadow-xs"
                  : "bg-slate-50 text-slate-600 hover:bg-slate-100"
              }`}
            >
              {st.replace("_", " ")}
            </button>
          ))}
        </div>

        {/* Category Dropdown */}
        <div className="w-full md:w-48">
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="w-full text-xs border border-slate-200 rounded-lg px-2.5 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500"
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.name}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Receipts Table */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/80 text-slate-600 font-semibold border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Merchant</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4 text-right">Amount</th>
                <th className="py-3 px-4 text-center">Confidence</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-400">
                    Loading receipts...
                  </td>
                </tr>
              ) : receipts.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-slate-400">
                    No receipts found matching your criteria.
                  </td>
                </tr>
              ) : (
                receipts.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/60 transition">
                    <td className="py-3 px-4">{getStatusBadge(r.status)}</td>
                    <td className="py-3 px-4 font-semibold text-slate-900">
                      {r.merchant_name || <span className="text-slate-400 italic">Unassigned</span>}
                    </td>
                    <td className="py-3 px-4">
                      {r.category ? (
                        <span className="text-[11px] font-medium bg-slate-100 text-slate-700 px-2 py-0.5 rounded-full">
                          {r.category}
                        </span>
                      ) : (
                        <span className="text-slate-400 text-[11px]">Uncategorized</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-600">
                      {r.transaction_date || <span className="text-slate-400 italic">-</span>}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-bold text-slate-900">
                      {r.total_amount ? `$${r.total_amount}` : "$0.00"}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {r.confidence_score !== null ? (
                        <span className="text-[11px] font-mono text-slate-600">
                          {Math.round(r.confidence_score * 100)}%
                        </span>
                      ) : (
                        "-"
                      )}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        onClick={() => onSelectReceipt(r.id)}
                        className="inline-flex items-center space-x-1 text-xs font-semibold text-emerald-700 hover:text-emerald-900 bg-emerald-50 hover:bg-emerald-100 px-3 py-1.5 rounded-md transition"
                      >
                        <span>Review</span>
                        <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="px-4 py-3 bg-slate-50/50 border-t border-slate-100 text-xs text-slate-500 flex justify-between items-center">
          <span>Showing {receipts.length} of {total} records</span>
          <span className="text-[11px]">ReceiptIQ Multi-Tenant Ledger</span>
        </div>
      </div>
    </div>
  );
};
