import { useEffect, useState } from "react";
import { Receipt, RefreshCw, ArrowLeft } from "lucide-react";
import { Category, ReceiptReviewSummary } from "./types/receipt";
import { ReceiptHistory } from "./components/ReceiptHistory";
import { ReceiptImageViewer } from "./components/ReceiptImageViewer";
import { ReceiptReviewForm } from "./components/ReceiptReviewForm";

export default function App() {
  const [currentView, setCurrentView] = useState<"history" | "review">("history");
  const [selectedReceiptId, setSelectedReceiptId] = useState<string | null>(null);
  const [reviewData, setReviewData] = useState<ReceiptReviewSummary | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loadingReview, setLoadingReview] = useState<boolean>(false);
  const [errorReview, setErrorReview] = useState<string | null>(null);

  // Fetch categories on mount
  useEffect(() => {
    fetch("http://localhost:8001/api/v1/categories")
      .then((res) => res.json())
      .then((data) => setCategories(data))
      .catch((err) => console.error("Categories fetch failed:", err));
  }, []);

  // Fetch review summary when receipt selected
  const loadReceiptReview = async (id: string) => {
    setLoadingReview(true);
    setErrorReview(null);
    try {
      const res = await fetch(`http://localhost:8001/api/v1/receipts/${id}/review`);
      if (!res.ok) throw new Error("Failed to load receipt review");
      const data = await res.json();
      setReviewData(data);
      setSelectedReceiptId(id);
      setCurrentView("review");
    } catch (err: any) {
      setErrorReview(err.message);
    } finally {
      setLoadingReview(false);
    }
  };

  const handleBackToHistory = () => {
    setCurrentView("history");
    setSelectedReceiptId(null);
    setReviewData(null);
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col font-sans text-slate-800">
      {/* Navigation Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between sticky top-0 z-40 shadow-xs">
        <div className="flex items-center space-x-3">
          <div
            onClick={handleBackToHistory}
            className="flex items-center space-x-2.5 cursor-pointer hover:opacity-90 transition"
          >
            <div className="bg-emerald-600 text-white p-2 rounded-lg shadow-xs">
              <Receipt className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="font-bold text-lg text-slate-900 tracking-tight">ReceiptIQ</span>
                <span className="text-[10px] bg-emerald-100 text-emerald-800 font-semibold px-2 py-0.5 rounded-full">
                  v0.4.0
                </span>
              </div>
              <p className="text-[11px] text-slate-500 font-medium">AI Intelligence & Human Review</p>
            </div>
          </div>
        </div>

        <div className="flex items-center space-x-4">
          <button
            onClick={handleBackToHistory}
            className={`text-xs font-semibold px-3 py-1.5 rounded-md transition ${
              currentView === "history"
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-100"
            }`}
          >
            Receipt Ledger
          </button>

          <div className="hidden sm:flex items-center space-x-1.5 text-xs text-slate-500 bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-lg">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <span className="font-medium text-slate-700">API Online (8001)</span>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 max-w-7xl mx-auto w-full p-4 md:p-6">
        {currentView === "history" ? (
          <ReceiptHistory
            onSelectReceipt={(id) => loadReceiptReview(id)}
            categories={categories}
          />
        ) : (
          <div className="h-full flex flex-col space-y-4">
            {loadingReview ? (
              <div className="flex-1 flex flex-col items-center justify-center py-20 text-slate-500">
                <RefreshCw className="w-8 h-8 animate-spin text-emerald-600 mb-3" />
                <p className="text-sm font-medium">Loading receipt documents and review data...</p>
              </div>
            ) : errorReview ? (
              <div className="bg-white p-8 rounded-xl border border-slate-200 text-center space-y-3">
                <p className="text-rose-600 font-semibold text-sm">{errorReview}</p>
                <button
                  onClick={handleBackToHistory}
                  className="inline-flex items-center space-x-1.5 text-xs text-slate-700 bg-slate-100 px-4 py-2 rounded-lg"
                >
                  <ArrowLeft className="w-4 h-4" />
                  <span>Return to Ledger</span>
                </button>
              </div>
            ) : reviewData ? (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
                {/* LEFT PANE: Document Image Viewer */}
                <div className="sticky top-20">
                  <ReceiptImageViewer
                    fileUrl={`http://localhost:8001${reviewData.file_url}`}
                    originalFilename={reviewData.original_filename}
                    mimeType={reviewData.mime_type}
                  />
                </div>

                {/* RIGHT PANE: Human Review & Corrections Form */}
                <div>
                  <ReceiptReviewForm
                    reviewData={reviewData}
                    categories={categories}
                    onRefresh={() => selectedReceiptId && loadReceiptReview(selectedReceiptId)}
                    onBack={handleBackToHistory}
                  />
                </div>
              </div>
            ) : null}
          </div>
        )}
      </main>
    </div>
  );
}
