import { useEffect, useState } from "react";
import {
  Receipt,
  RefreshCw,
  ArrowLeft,
  LogOut,
  User as UserIcon,
  ShieldCheck,
  BarChart3,
  ListFilter,
} from "lucide-react";
import { Category, ReceiptReviewSummary } from "./types/receipt";
import { ReceiptHistory } from "./components/ReceiptHistory";
import { ReceiptImageViewer } from "./components/ReceiptImageViewer";
import { ReceiptReviewForm } from "./components/ReceiptReviewForm";
import { AnalyticsDashboard } from "./components/AnalyticsDashboard";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AuthView } from "./components/AuthView";

function MainDashboard() {
  const { user, logout, authFetch } = useAuth();
  const [currentView, setCurrentView] = useState<"analytics" | "history" | "review">("analytics");
  const [previousView, setPreviousView] = useState<"analytics" | "history">("analytics");
  const [selectedReceiptId, setSelectedReceiptId] = useState<string | null>(null);
  const [reviewData, setReviewData] = useState<ReceiptReviewSummary | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loadingReview, setLoadingReview] = useState<boolean>(false);
  const [errorReview, setErrorReview] = useState<string | null>(null);

  // Fetch categories on mount with auth
  useEffect(() => {
    authFetch("http://localhost:8001/api/v1/categories")
      .then((res) => {
        if (!res.ok) throw new Error("Failed to load categories");
        return res.json();
      })
      .then((data) => setCategories(data))
      .catch((err) => console.error("Categories fetch failed:", err));
  }, []);

  // Fetch review summary when receipt selected
  const loadReceiptReview = async (id: string, fromView?: "analytics" | "history") => {
    if (fromView) {
      setPreviousView(fromView);
    } else if (currentView === "analytics" || currentView === "history") {
      setPreviousView(currentView);
    }
    setLoadingReview(true);
    setErrorReview(null);
    try {
      const res = await authFetch(`http://localhost:8001/api/v1/receipts/${id}/review`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to load receipt review");
      }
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

  const handleReturnFromReview = () => {
    setCurrentView(previousView);
    setSelectedReceiptId(null);
    setReviewData(null);
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col font-sans text-slate-800">
      {/* Navigation Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between sticky top-0 z-40 shadow-xs">
        <div className="flex items-center space-x-3">
          <div
            onClick={() => {
              setCurrentView("analytics");
              setSelectedReceiptId(null);
              setReviewData(null);
            }}
            className="flex items-center space-x-2.5 cursor-pointer hover:opacity-90 transition"
          >
            <div className="bg-emerald-600 text-white p-2 rounded-lg shadow-xs">
              <Receipt className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="font-bold text-lg text-slate-900 tracking-tight">ReceiptIQ</span>
                <span className="text-[10px] bg-emerald-100 text-emerald-800 font-semibold px-2 py-0.5 rounded-full">
                  v0.6.0
                </span>
              </div>
              <p className="text-[11px] text-slate-500 font-medium">
                AI Receipt Intelligence & Financial Analytics
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center space-x-2 sm:space-x-3">
          {/* Primary Navigation Pills */}
          <div className="flex items-center bg-slate-100 p-1 rounded-lg border border-slate-200">
            <button
              onClick={() => {
                setCurrentView("analytics");
                setSelectedReceiptId(null);
                setReviewData(null);
              }}
              className={`inline-flex items-center space-x-1.5 text-xs font-semibold px-3 py-1.5 rounded-md transition ${
                currentView === "analytics"
                  ? "bg-slate-900 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" />
              <span>Analytics Dashboard</span>
            </button>

            <button
              onClick={() => {
                setCurrentView("history");
                setSelectedReceiptId(null);
                setReviewData(null);
              }}
              className={`inline-flex items-center space-x-1.5 text-xs font-semibold px-3 py-1.5 rounded-md transition ${
                currentView === "history"
                  ? "bg-slate-900 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <ListFilter className="w-3.5 h-3.5" />
              <span>Receipt Ledger</span>
            </button>
          </div>

          {/* User profile & isolation indicator */}
          <div className="hidden md:flex items-center space-x-2 bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-lg text-xs">
            <div className="w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center font-bold text-[10px]">
              <UserIcon className="w-3 h-3" />
            </div>
            <div className="text-left leading-tight">
              <p className="font-medium text-slate-800 truncate max-w-[150px]">
                {user?.full_name || user?.email}
              </p>
              <div className="flex items-center space-x-1 text-[10px] text-slate-400">
                <ShieldCheck className="w-3 h-3 text-emerald-500" />
                <span>Tenant Isolated</span>
              </div>
            </div>
          </div>

          {/* Sign Out Button */}
          <button
            onClick={() => logout()}
            className="flex items-center space-x-1 text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50 px-2.5 py-1.5 rounded-lg font-medium transition"
            title="Sign out of current workspace"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Sign Out</span>
          </button>
        </div>
      </header>

      {/* Main Container */}
      <main className="flex-1 max-w-7xl mx-auto w-full p-4 md:p-6">
        {currentView === "analytics" ? (
          <AnalyticsDashboard
            categories={categories}
            onSelectReceipt={(id) => loadReceiptReview(id, "analytics")}
          />
        ) : currentView === "history" ? (
          <ReceiptHistory
            onSelectReceipt={(id) => loadReceiptReview(id, "history")}
            categories={categories}
          />
        ) : (
          <div className="h-full flex flex-col space-y-4">
            {loadingReview ? (
              <div className="flex-1 flex flex-col items-center justify-center py-20 text-slate-500">
                <RefreshCw className="w-8 h-8 animate-spin text-emerald-600 mb-3" />
                <p className="text-sm font-medium">Loading secure receipt document and review data...</p>
              </div>
            ) : errorReview ? (
              <div className="bg-white p-8 rounded-xl border border-slate-200 text-center space-y-3">
                <p className="text-rose-600 font-semibold text-sm">{errorReview}</p>
                <button
                  onClick={handleReturnFromReview}
                  className="inline-flex items-center space-x-1.5 text-xs text-slate-700 bg-slate-100 px-4 py-2 rounded-lg"
                >
                  <ArrowLeft className="w-4 h-4" />
                  <span>Return</span>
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
                    onBack={handleReturnFromReview}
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

function AppContent() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 flex flex-col items-center justify-center text-slate-400">
        <RefreshCw className="w-8 h-8 animate-spin text-emerald-500 mb-3" />
        <p className="text-sm font-medium">Authenticating tenant workspace...</p>
      </div>
    );
  }

  if (!user) {
    return <AuthView />;
  }

  return <MainDashboard />;
}

export default function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}
