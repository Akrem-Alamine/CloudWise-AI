"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getMe, getAnalyses, logout, isAuthenticated } from "@/lib/api";
import Link from "next/link";

interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  totp_enabled: boolean;
}

interface Analysis {
  id: string;
  title: string;
  status: string;
  overall_score: number | null;
  language: string | null;
  cloud_provider_recommendation: string | null;
  created_at: string;
}

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/auth");
      return;
    }
    (async () => {
      try {
        const [u, a] = await Promise.all([getMe(), getAnalyses()]);
        setUser(u);
        setAnalyses(a.items);
        setTotal(a.total);
      } catch {
        router.replace("/auth");
      } finally {
        setLoading(false);
      }
    })();
  }, [router]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500" />
      </div>
    );
  }

  const statusColor = (s: string) => {
    switch (s) {
      case "completed": return "text-green-400 bg-green-900/30 border-green-800";
      case "processing": return "text-yellow-400 bg-yellow-900/30 border-yellow-800";
      case "failed": return "text-red-400 bg-red-900/30 border-red-800";
      default: return "text-gray-400 bg-gray-800 border-gray-700";
    }
  };

  const scoreColor = (s: number | null) => {
    if (s === null) return "text-gray-500";
    if (s >= 80) return "text-green-400";
    if (s >= 60) return "text-yellow-400";
    if (s >= 40) return "text-orange-400";
    return "text-red-400";
  };

  return (
    <div className="min-h-screen">
      {/* Nav */}
      <nav className="border-b border-gray-800 bg-gray-900/80 backdrop-blur sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <h1 className="text-xl font-bold bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent">
            CloudWise AI
          </h1>
          <div className="flex items-center gap-4">
            <span className="text-sm text-gray-400">{user?.email}</span>
            <button onClick={logout} className="text-sm text-gray-400 hover:text-white transition">
              Sign Out
            </button>
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-6 py-8">
        {/* Welcome + Stats */}
        <div className="mb-8">
          <h2 className="text-2xl font-bold mb-1">Welcome back, {user?.full_name}</h2>
          <p className="text-gray-400">Manage your code analyses and cloud configurations</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <div className="text-3xl font-bold text-blue-400">{total}</div>
            <div className="text-sm text-gray-400 mt-1">Total Analyses</div>
          </div>
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <div className="text-3xl font-bold text-green-400">
              {analyses.filter(a => a.status === "completed").length}
            </div>
            <div className="text-sm text-gray-400 mt-1">Completed</div>
          </div>
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <div className="text-3xl font-bold text-yellow-400">
              {analyses.filter(a => a.status === "processing").length}
            </div>
            <div className="text-sm text-gray-400 mt-1">In Progress</div>
          </div>
        </div>

        {/* New Analysis Button */}
        <div className="flex justify-between items-center mb-6">
          <h3 className="text-lg font-semibold">Your Analyses</h3>
          <Link
            href="/analysis"
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg text-sm font-medium transition"
          >
            + New Analysis
          </Link>
        </div>

        {/* Analyses List */}
        {analyses.length === 0 ? (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-12 text-center">
            <div className="text-gray-500 text-lg mb-4">No analyses yet</div>
            <Link
              href="/analysis"
              className="px-6 py-3 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition inline-block"
            >
              Run Your First Analysis
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {analyses.map((a) => (
              <Link
                key={a.id}
                href={`/analysis/${a.id}`}
                className="block bg-gray-900 border border-gray-800 rounded-xl p-5 hover:border-gray-600 transition"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-medium text-white">{a.title}</div>
                    <div className="text-sm text-gray-400 mt-1">
                      {a.language && <span className="mr-3">{a.language}</span>}
                      {new Date(a.created_at).toLocaleDateString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    {a.overall_score !== null && (
                      <div className={`text-2xl font-bold ${scoreColor(a.overall_score)}`}>
                        {a.overall_score}
                      </div>
                    )}
                    <span className={`px-3 py-1 rounded-full text-xs border ${statusColor(a.status)}`}>
                      {a.status}
                    </span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
