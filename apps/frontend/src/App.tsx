import { useEffect, useState } from "react";
import { Receipt, CheckCircle, Database, Server, ArrowRight } from "lucide-react";

interface HealthData {
  status: string;
  service: string;
  version: string;
  database: string;
  environment: string;
}

export default function App() {
  const [health, setHealth] = useState<HealthData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("http://localhost:8001/api/v1/health")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        setHealth(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-between">
      {/* Navigation */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center space-x-2">
          <div className="bg-emerald-600 text-white p-2 rounded-lg">
            <Receipt className="w-5 h-5" />
          </div>
          <span className="font-bold text-xl text-slate-800 tracking-tight">ReceiptIQ</span>
          <span className="text-xs bg-emerald-100 text-emerald-800 font-medium px-2 py-0.5 rounded-full">v0.1.0</span>
        </div>
        <div className="text-sm text-slate-500 font-medium">
          Phase 1 Foundation
        </div>
      </header>

      {/* Hero Content */}
      <main className="max-w-4xl mx-auto w-full px-6 py-12 flex-1 flex flex-col justify-center">
        <div className="text-center mb-10">
          <h1 className="text-4xl font-extrabold text-slate-900 tracking-tight sm:text-5xl">
            AI-Powered Receipt Intelligence
          </h1>
          <p className="mt-4 text-lg text-slate-600 max-w-2xl mx-auto">
            Transform unstructured receipt images into validated, searchable, and actionable expense records.
          </p>
        </div>

        {/* System Health Card */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 mb-8">
          <h2 className="text-sm font-semibold uppercase text-slate-500 tracking-wider mb-4">
            System & Infrastructure Status
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 rounded-lg bg-slate-50 border border-slate-100 flex items-center space-x-3">
              <Server className="w-6 h-6 text-emerald-600" />
              <div>
                <p className="text-xs text-slate-500 font-medium">FastAPI Backend</p>
                <p className="text-sm font-bold text-slate-800">
                  {loading ? "Checking..." : error ? "Offline" : "Healthy (v0.1.0)"}
                </p>
              </div>
            </div>

            <div className="p-4 rounded-lg bg-slate-50 border border-slate-100 flex items-center space-x-3">
              <Database className="w-6 h-6 text-indigo-600" />
              <div>
                <p className="text-xs text-slate-500 font-medium">PostgreSQL</p>
                <p className="text-sm font-bold text-slate-800">
                  {loading ? "Checking..." : health ? health.database : "Ready"}
                </p>
              </div>
            </div>

            <div className="p-4 rounded-lg bg-slate-50 border border-slate-100 flex items-center space-x-3">
              <CheckCircle className="w-6 h-6 text-emerald-600" />
              <div>
                <p className="text-xs text-slate-500 font-medium">Vite + React 18</p>
                <p className="text-sm font-bold text-slate-800">Operational</p>
              </div>
            </div>
          </div>
        </div>

        {/* Next Steps Card */}
        <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-6 text-emerald-900 flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-emerald-950">Phase 1 Foundation Ready</h3>
            <p className="text-sm text-emerald-800 mt-1">
              Backend API, PostgreSQL schema, Alembic migrations, and React frontend are configured.
            </p>
          </div>
          <div className="flex items-center text-sm font-semibold text-emerald-800 space-x-1">
            <span>Proceed to Phase 2</span>
            <ArrowRight className="w-4 h-4" />
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 py-4 px-6 text-center text-xs text-slate-400">
        ReceiptIQ Platform &copy; 2026. Built with FastAPI, PostgreSQL, and React.
      </footer>
    </div>
  );
}
