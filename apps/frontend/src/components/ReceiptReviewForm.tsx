import React, { useState, useEffect } from "react";
import {
  CheckCircle2,
  AlertTriangle,
  Save,
  Check,
  X,
  Plus,
  Trash2,
  History,
  ShieldAlert,
} from "lucide-react";
import {
  ReceiptReviewSummary,
  LineItem,
  Category,
} from "../types/receipt";
import { useAuth } from "../context/AuthContext";

interface Props {
  reviewData: ReceiptReviewSummary;
  categories: Category[];
  onRefresh: () => void;
  onBack: () => void;
}

export const ReceiptReviewForm: React.FC<Props> = ({
  reviewData,
  categories,
  onRefresh,
  onBack,
}) => {
  const { authFetch } = useAuth();
  // Form State initialized from reviewData
  const [merchantName, setMerchantName] = useState(reviewData.merchant.name || "");
  const [merchantAddress, setMerchantAddress] = useState(reviewData.merchant.address || "");
  const [transactionDate, setTransactionDate] = useState(reviewData.transaction.date || "");
  const [currency, setCurrency] = useState(reviewData.transaction.currency || "USD");
  const [receiptNumber, setReceiptNumber] = useState(reviewData.transaction.receipt_number || "");
  const [selectedCategory, setSelectedCategory] = useState(reviewData.category?.slug || "other");

  const [subtotal, setSubtotal] = useState(reviewData.financial.subtotal || "");
  const [tax, setTax] = useState(reviewData.financial.tax || "");
  const [discount, setDiscount] = useState(reviewData.financial.discount || "0.00");
  const [tip, setTip] = useState(reviewData.financial.tip || "");
  const [total, setTotal] = useState(reviewData.financial.total || "0.00");

  const [lineItems, setLineItems] = useState<LineItem[]>(reviewData.line_items || []);
  const [notes, setNotes] = useState("");

  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [showAudit, setShowAudit] = useState(false);

  // Sync state if reviewData updates
  useEffect(() => {
    setMerchantName(reviewData.merchant.name || "");
    setMerchantAddress(reviewData.merchant.address || "");
    setTransactionDate(reviewData.transaction.date || "");
    setCurrency(reviewData.transaction.currency || "USD");
    setReceiptNumber(reviewData.transaction.receipt_number || "");
    setSelectedCategory(reviewData.category?.slug || "other");
    setSubtotal(reviewData.financial.subtotal || "");
    setTax(reviewData.financial.tax || "");
    setDiscount(reviewData.financial.discount || "0.00");
    setTip(reviewData.financial.tip || "");
    setTotal(reviewData.financial.total || "0.00");
    setLineItems(reviewData.line_items || []);
  }, [reviewData]);

  // Handle line item changes
  const updateLineItem = (index: number, field: keyof LineItem, val: any) => {
    const updated = [...lineItems];
    updated[index] = { ...updated[index], [field]: val };
    setLineItems(updated);
  };

  const addLineItem = () => {
    setLineItems([
      ...lineItems,
      { description: "New Item", quantity: "1.00", unit_price: "0.00", line_total: "0.00" },
    ]);
  };

  const removeLineItem = (index: number) => {
    setLineItems(lineItems.filter((_, i) => i !== index));
  };

  // Submit field corrections
  const handleSaveCorrections = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const payload = {
        merchant_name: merchantName || null,
        merchant_address: merchantAddress || null,
        transaction_date: transactionDate || null,
        currency,
        receipt_number: receiptNumber || null,
        subtotal: subtotal ? String(subtotal) : null,
        tax: tax ? String(tax) : null,
        discount: discount ? String(discount) : null,
        tip: tip ? String(tip) : null,
        total: String(total),
        line_items: lineItems.map((item) => ({
          description: item.description,
          quantity: String(item.quantity),
          unit_price: item.unit_price ? String(item.unit_price) : null,
          line_total: String(item.line_total),
        })),
        category_slug: selectedCategory,
        notes: notes || "User field corrections applied",
      };

      const res = await authFetch(`http://localhost:8001/api/v1/receipts/${reviewData.receipt_id}/correct`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Correction update failed");
      }

      setFeedback({ type: "success", message: "Corrections saved and validation updated successfully." });
      onRefresh();
    } catch (err: any) {
      setFeedback({ type: "error", message: err.message });
    } finally {
      setSaving(false);
    }
  };

  // Approve Receipt
  const handleApprove = async () => {
    setApproving(true);
    setFeedback(null);
    try {
      const res = await authFetch(`http://localhost:8001/api/v1/receipts/${reviewData.receipt_id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: "Approved via review dashboard" }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Approval failed");
      }

      setFeedback({ type: "success", message: "Receipt approved successfully!" });
      onRefresh();
    } catch (err: any) {
      setFeedback({ type: "error", message: err.message });
    } finally {
      setApproving(false);
    }
  };

  // Reject Receipt
  const handleReject = async () => {
    if (!rejectReason.trim()) {
      alert("Please provide a reason for rejecting this receipt.");
      return;
    }
    setRejecting(true);
    setFeedback(null);
    try {
      const res = await authFetch(`http://localhost:8001/api/v1/receipts/${reviewData.receipt_id}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: rejectReason, notes: "Rejected via review interface" }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Rejection failed");
      }

      setShowRejectModal(false);
      setFeedback({ type: "success", message: "Receipt rejected." });
      onRefresh();
    } catch (err: any) {
      setFeedback({ type: "error", message: err.message });
    } finally {
      setRejecting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "approved":
        return <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-800">Approved</span>;
      case "rejected":
        return <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-rose-100 text-rose-800">Rejected</span>;
      case "needs_review":
        return <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-amber-100 text-amber-800">Needs Review</span>;
      default:
        return <span className="px-2.5 py-1 text-xs font-semibold rounded-full bg-slate-100 text-slate-800">{status}</span>;
    }
  };

  return (
    <div className="flex flex-col h-full bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/50">
        <div className="flex items-center space-x-3">
          <button
            onClick={onBack}
            className="text-xs font-medium text-slate-500 hover:text-slate-800 bg-white border border-slate-200 px-2.5 py-1 rounded-md transition shadow-xs"
          >
            ← Back
          </button>
          <h2 className="font-bold text-slate-900 text-lg">Receipt Review</h2>
          {getStatusBadge(reviewData.status)}
          {reviewData.is_corrected && (
            <span className="text-[10px] bg-indigo-50 text-indigo-700 font-mono px-2 py-0.5 rounded border border-indigo-200">
              Rev #{reviewData.correction_version}
            </span>
          )}
        </div>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => setShowAudit(!showAudit)}
            className="flex items-center space-x-1.5 text-xs text-slate-600 bg-white border border-slate-200 hover:bg-slate-50 px-3 py-1.5 rounded-lg transition"
          >
            <History className="w-3.5 h-3.5 text-slate-500" />
            <span>Audit Trail ({reviewData.audit_trail.length})</span>
          </button>
        </div>
      </div>

      {/* Main Review Form Body */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {/* Feedback Alert */}
        {feedback && (
          <div
            className={`p-3 rounded-lg text-sm flex items-center justify-between ${
              feedback.type === "success"
                ? "bg-emerald-50 text-emerald-900 border border-emerald-200"
                : "bg-rose-50 text-rose-900 border border-rose-200"
            }`}
          >
            <span>{feedback.message}</span>
            <button onClick={() => setFeedback(null)} className="text-slate-500 hover:text-slate-800">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Duplicate Candidates Alert */}
        {reviewData.duplicate_candidates.length > 0 && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-amber-950">
            <div className="flex items-center space-x-2 font-semibold text-sm mb-1 text-amber-900">
              <ShieldAlert className="w-4 h-4 text-amber-700" />
              <span>Duplicate Warning: {reviewData.duplicate_candidates.length} potential matching receipt(s) detected</span>
            </div>
            <div className="space-y-1.5 mt-2">
              {reviewData.duplicate_candidates.map((dup, i) => (
                <div key={i} className="text-xs bg-white/70 p-2 rounded border border-amber-200 flex justify-between items-center">
                  <div>
                    <span className="font-semibold uppercase text-[10px] bg-amber-200 text-amber-900 px-1 rounded mr-2">
                      {dup.match_type}
                    </span>
                    <span>{dup.details}</span>
                  </div>
                  <span className="font-mono text-amber-800 text-[11px]">
                    Conflicting ID: {dup.conflicting_receipt_id.slice(0, 8)}...
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Validation & Mathematical Consistency Box */}
        <div
          className={`p-4 rounded-xl border ${
            reviewData.validation.is_valid && reviewData.validation.arithmetic_consistent
              ? "bg-emerald-50/70 border-emerald-200 text-emerald-950"
              : "bg-rose-50/80 border-rose-200 text-rose-950"
          }`}
        >
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-2 font-semibold text-sm">
              {reviewData.validation.is_valid && reviewData.validation.arithmetic_consistent ? (
                <>
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>Validation Passed: Balanced Financial Reconciliation</span>
                </>
              ) : (
                <>
                  <AlertTriangle className="w-4 h-4 text-rose-600" />
                  <span>Reconciliation Discrepancy Detected</span>
                </>
              )}
            </div>
            <div className="text-xs font-mono">
              Computed: ${reviewData.validation.computed_total || "0.00"} | Extracted: ${total}
            </div>
          </div>

          {reviewData.validation.issues.length > 0 && (
            <ul className="text-xs space-y-1 text-rose-800 list-disc list-inside mt-2">
              {reviewData.validation.issues.map((iss, i) => (
                <li key={i}>{iss}</li>
              ))}
            </ul>
          )}

          {reviewData.validation.warnings.length > 0 && (
            <ul className="text-xs space-y-1 text-amber-800 list-disc list-inside mt-1">
              {reviewData.validation.warnings.map((warn, i) => (
                <li key={i}>{warn}</li>
              ))}
            </ul>
          )}
        </div>

        {/* Section 1: Merchant & Transaction Information */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
              Merchant Name
            </label>
            <input
              type="text"
              value={merchantName}
              onChange={(e) => setMerchantName(e.target.value)}
              className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"
              placeholder="e.g. Walmart, Whole Foods"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
              Expense Category
            </label>
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 bg-white focus:ring-2 focus:ring-emerald-500 focus:outline-none"
            >
              {categories.map((cat) => (
                <option key={cat.id} value={cat.slug}>
                  {cat.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
              Transaction Date (YYYY-MM-DD)
            </label>
            <input
              type="text"
              value={transactionDate}
              onChange={(e) => setTransactionDate(e.target.value)}
              className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"
              placeholder="2024-05-18"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
                Currency
              </label>
              <input
                type="text"
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none uppercase"
                maxLength={3}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
                Receipt #
              </label>
              <input
                type="text"
                value={receiptNumber}
                onChange={(e) => setReceiptNumber(e.target.value)}
                className="w-full text-sm border border-slate-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-emerald-500 focus:outline-none"
                placeholder="INV-9981"
              />
            </div>
          </div>
        </div>

        {/* Section 2: Financial Breakdown */}
        <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 mb-3">
            Financial Totals ($)
          </h3>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Subtotal</label>
              <input
                type="text"
                value={subtotal}
                onChange={(e) => setSubtotal(e.target.value)}
                className="w-full text-sm font-mono border border-slate-300 rounded px-2.5 py-1.5 bg-white"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Tax</label>
              <input
                type="text"
                value={tax}
                onChange={(e) => setTax(e.target.value)}
                className="w-full text-sm font-mono border border-slate-300 rounded px-2.5 py-1.5 bg-white"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Discount</label>
              <input
                type="text"
                value={discount}
                onChange={(e) => setDiscount(e.target.value)}
                className="w-full text-sm font-mono border border-slate-300 rounded px-2.5 py-1.5 bg-white"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Tip</label>
              <input
                type="text"
                value={tip}
                onChange={(e) => setTip(e.target.value)}
                className="w-full text-sm font-mono border border-slate-300 rounded px-2.5 py-1.5 bg-white"
                placeholder="0.00"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-900 mb-1">Grand Total</label>
              <input
                type="text"
                value={total}
                onChange={(e) => setTotal(e.target.value)}
                className="w-full text-sm font-bold font-mono border-2 border-emerald-500 rounded px-2.5 py-1.5 bg-white"
                placeholder="0.00"
              />
            </div>
          </div>
        </div>

        {/* Section 3: Itemized Line Items Editor */}
        <div className="border border-slate-200 rounded-xl overflow-hidden">
          <div className="bg-slate-50 px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              Itemized Line Items ({lineItems.length})
            </h3>
            <button
              onClick={addLineItem}
              className="flex items-center space-x-1 text-xs font-medium text-emerald-700 hover:text-emerald-800 bg-emerald-50 hover:bg-emerald-100 px-2.5 py-1 rounded transition"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Line Item</span>
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100/70 text-slate-600 font-semibold border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3">Description</th>
                  <th className="py-2.5 px-3 w-20">Qty</th>
                  <th className="py-2.5 px-3 w-24">Unit Price</th>
                  <th className="py-2.5 px-3 w-28">Total</th>
                  <th className="py-2.5 px-2 w-10 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lineItems.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-4 text-center text-slate-400">
                      No line items extracted. Click "Add Line Item" to enter items manually.
                    </td>
                  </tr>
                ) : (
                  lineItems.map((item, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/50">
                      <td className="py-2 px-3">
                        <input
                          type="text"
                          value={item.description}
                          onChange={(e) => updateLineItem(idx, "description", e.target.value)}
                          className="w-full border border-slate-200 rounded px-2 py-1 text-xs"
                        />
                      </td>
                      <td className="py-2 px-3">
                        <input
                          type="text"
                          value={String(item.quantity)}
                          onChange={(e) => updateLineItem(idx, "quantity", e.target.value)}
                          className="w-full border border-slate-200 rounded px-2 py-1 text-xs font-mono"
                        />
                      </td>
                      <td className="py-2 px-3">
                        <input
                          type="text"
                          value={item.unit_price ? String(item.unit_price) : ""}
                          onChange={(e) => updateLineItem(idx, "unit_price", e.target.value)}
                          className="w-full border border-slate-200 rounded px-2 py-1 text-xs font-mono"
                          placeholder="0.00"
                        />
                      </td>
                      <td className="py-2 px-3">
                        <input
                          type="text"
                          value={String(item.line_total)}
                          onChange={(e) => updateLineItem(idx, "line_total", e.target.value)}
                          className="w-full border border-slate-200 rounded px-2 py-1 text-xs font-mono font-medium"
                        />
                      </td>
                      <td className="py-2 px-2 text-center">
                        <button
                          onClick={() => removeLineItem(idx)}
                          className="text-slate-400 hover:text-rose-600 p-1 transition"
                          title="Remove item"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Section 4: Audit Notes */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wide mb-1">
            Correction Notes / Justification
          </label>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Corrected sales tax rate from 13% paper slip"
            className="w-full text-xs border border-slate-300 rounded-lg px-3 py-2 bg-white focus:ring-2 focus:ring-emerald-500 focus:outline-none"
          />
        </div>

        {/* Section 5: Audit Trail Drawer */}
        {showAudit && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-3 flex items-center space-x-1.5">
              <History className="w-4 h-4 text-slate-500" />
              <span>Full Historical Audit Trail</span>
            </h3>
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {reviewData.audit_trail.length === 0 ? (
                <p className="text-xs text-slate-500">No modifications logged yet.</p>
              ) : (
                reviewData.audit_trail.map((log) => (
                  <div key={log.id} className="text-xs bg-white p-2.5 rounded border border-slate-200 space-y-1">
                    <div className="flex justify-between items-center">
                      <span className="font-semibold text-slate-800">{log.action}</span>
                      <span className="text-[10px] text-slate-400">{new Date(log.created_at).toLocaleString()}</span>
                    </div>
                    {log.field_name && (
                      <p className="text-slate-600">
                        Field <span className="font-mono font-medium">{log.field_name}</span>:{" "}
                        <span className="text-rose-600 line-through">{log.old_value || "null"}</span> →{" "}
                        <span className="text-emerald-700 font-medium">{log.new_value}</span>
                      </p>
                    )}
                    {log.notes && <p className="text-[11px] text-slate-500 italic">{log.notes}</p>}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>

      {/* Action Footer Bar */}
      <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
        <button
          onClick={handleSaveCorrections}
          disabled={saving}
          className="flex items-center space-x-1.5 bg-white border border-slate-300 hover:bg-slate-100 text-slate-800 font-medium text-xs px-4 py-2 rounded-lg transition shadow-xs"
        >
          <Save className="w-4 h-4 text-slate-600" />
          <span>{saving ? "Saving..." : "Save Corrections"}</span>
        </button>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => setShowRejectModal(true)}
            disabled={rejecting || reviewData.status === "rejected"}
            className="flex items-center space-x-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 font-medium text-xs px-3.5 py-2 rounded-lg transition disabled:opacity-50"
          >
            <X className="w-4 h-4" />
            <span>Reject</span>
          </button>

          <button
            onClick={handleApprove}
            disabled={approving || !reviewData.can_approve || reviewData.status === "approved"}
            className="flex items-center space-x-1.5 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs px-5 py-2 rounded-lg transition shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
            title={
              !reviewData.can_approve
                ? "Cannot approve: Fix reconciliation discrepancies or total amount first."
                : "Approve receipt"
            }
          >
            <Check className="w-4 h-4" />
            <span>{approving ? "Approving..." : reviewData.status === "approved" ? "Approved" : "Approve Receipt"}</span>
          </button>
        </div>
      </div>

      {/* Rejection Modal */}
      {showRejectModal && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 border border-slate-200">
            <h3 className="font-bold text-slate-900 text-base mb-2">Reject Receipt</h3>
            <p className="text-xs text-slate-600 mb-4">
              Please provide a clear reason for rejecting this document (e.g., Unreadable image, Fraudulent receipt, Incurred privately).
            </p>
            <textarea
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Enter rejection reason..."
              className="w-full text-xs border border-slate-300 rounded-lg p-2.5 mb-4 focus:ring-2 focus:ring-rose-500 focus:outline-none"
              rows={3}
            />
            <div className="flex justify-end space-x-2">
              <button
                onClick={() => setShowRejectModal(false)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                onClick={handleReject}
                disabled={rejecting}
                className="px-4 py-1.5 rounded-lg text-xs font-semibold bg-rose-600 hover:bg-rose-700 text-white"
              >
                {rejecting ? "Rejecting..." : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
