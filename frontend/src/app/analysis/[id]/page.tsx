"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { getAnalysis, getAnalysisReport } from "@/lib/api";
import Link from "next/link";

interface Analysis {
  id: string;
  title: string;
  description: string | null;
  status: string;
  language: string | null;
  overall_score: number | null;
  pillar_scores: Record<string, number> | null;
  cloud_provider_recommendation: string | null;
  created_at: string;
  completed_at: string | null;
}

interface Report {
  executive_summary: string | null;
  security_findings: Record<string, unknown> | null;
  best_practices_findings: Record<string, unknown> | null;
  cloud_config_recommendations: Record<string, unknown> | null;
  full_report: Record<string, unknown> | null;
}

const PILLARS = [
  { key: "security", label: "Security", icon: "🛡" },
  { key: "maintainability", label: "Maintainability", icon: "🔧" },
  { key: "scalability", label: "Scalability", icon: "📈" },
  { key: "observability", label: "Observability", icon: "👁" },
  { key: "testability", label: "Testability", icon: "🧪" },
  { key: "modularity", label: "Modularity", icon: "🧩" },
  { key: "efficiency", label: "Efficiency", icon: "⚡" },
];

export default function AnalysisDetail() {
  const params = useParams();
  const id = params.id as string;
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);

  const fetchData = async () => {
    try {
      const a = await getAnalysis(id);
      setAnalysis(a);
      if (a.status === "completed") {
        const r = await getAnalysisReport(id);
        setReport(r);
        setPolling(false);
      } else if (a.status === "processing") {
        setPolling(true);
      } else {
        setPolling(false);
      }
    } catch {
      // handled
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [id]);

  useEffect(() => {
    if (!polling) return;
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, [polling]);

  const scoreColor = (s: number) => {
    if (s >= 80) return "text-green-400";
    if (s >= 60) return "text-yellow-400";
    if (s >= 40) return "text-orange-400";
    return "text-red-400";
  };

  const scoreBarColor = (s: number) => {
    if (s >= 80) return "bg-green-500";
    if (s >= 60) return "bg-yellow-500";
    if (s >= 40) return "bg-orange-500";
    return "bg-red-500";
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500" />
      </div>
    );
  }

  if (!analysis) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-gray-400">Analysis not found</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <nav className="border-b border-gray-800 bg-gray-900/80 backdrop-blur sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center gap-4">
          <Link href="/dashboard" className="text-gray-400 hover:text-white transition">
            &larr; Dashboard
          </Link>
          <span className="text-gray-600">/</span>
          <span className="text-white font-medium">{analysis.title}</span>
        </div>
      </nav>

      <main className="max-w-6xl mx-auto px-6 py-8">
        {/* Status Banner */}
        {analysis.status === "processing" && (
          <div className="mb-6 p-4 bg-yellow-900/20 border border-yellow-800 rounded-xl flex items-center gap-3">
            <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-yellow-400" />
            <div>
              <div className="text-yellow-300 font-medium">Analysis in progress</div>
              <div className="text-yellow-400/70 text-sm">
                6 AI agents are analyzing your code across 7 pillars. This may take a minute...
              </div>
            </div>
          </div>
        )}

        {analysis.status === "failed" && (
          <div className="mb-6 p-4 bg-red-900/20 border border-red-800 rounded-xl">
            <div className="text-red-300 font-medium">Analysis failed</div>
            <div className="text-red-400/70 text-sm">
              Something went wrong during analysis. Please try again.
            </div>
          </div>
        )}

        {/* Overall Score */}
        {analysis.overall_score !== null && (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8 mb-6">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-gray-400 text-sm mb-1">Overall Score</div>
                <div className={`text-6xl font-bold ${scoreColor(analysis.overall_score)}`}>
                  {analysis.overall_score}
                  <span className="text-2xl text-gray-500">/100</span>
                </div>
              </div>
              {analysis.cloud_provider_recommendation && (
                <div className="text-right">
                  <div className="text-gray-400 text-sm mb-1">Recommended Cloud</div>
                  <div className="text-2xl font-bold text-blue-400 uppercase">
                    {analysis.cloud_provider_recommendation}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Pillar Scores */}
        {analysis.pillar_scores && (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8 mb-6">
            <h3 className="text-lg font-semibold mb-6">Quality Pillar Scores</h3>
            <div className="space-y-4">
              {PILLARS.map(({ key, label, icon }) => {
                const score = (analysis.pillar_scores as Record<string, number>)?.[key];
                if (score === undefined) return null;
                return (
                  <div key={key} className="flex items-center gap-4">
                    <div className="w-40 flex items-center gap-2 text-sm">
                      <span>{icon}</span>
                      <span className="text-gray-300">{label}</span>
                    </div>
                    <div className="flex-1 bg-gray-800 rounded-full h-3 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-1000 ${scoreBarColor(score)}`}
                        style={{ width: `${score}%` }}
                      />
                    </div>
                    <div className={`w-12 text-right font-bold ${scoreColor(score)}`}>
                      {score}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Executive Summary */}
        {report?.executive_summary && (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8 mb-6">
            <h3 className="text-lg font-semibold mb-4">Executive Summary</h3>
            <p className="text-gray-300 leading-relaxed whitespace-pre-wrap">
              {report.executive_summary}
            </p>
          </div>
        )}

        {/* Security Findings */}
        {report?.security_findings && (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8 mb-6">
            <h3 className="text-lg font-semibold mb-4">Security Findings</h3>
            <pre className="text-sm text-gray-300 bg-gray-950 rounded-lg p-4 overflow-x-auto">
              {JSON.stringify(report.security_findings, null, 2)}
            </pre>
          </div>
        )}

        {/* Cloud Recommendations */}
        {report?.cloud_config_recommendations && (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8 mb-6">
            <h3 className="text-lg font-semibold mb-4">Cloud Recommendations</h3>
            <pre className="text-sm text-gray-300 bg-gray-950 rounded-lg p-4 overflow-x-auto">
              {JSON.stringify(report.cloud_config_recommendations, null, 2)}
            </pre>
          </div>
        )}

        {/* Metadata */}
        <div className="bg-gray-900 border border-gray-800 rounded-2xl p-8">
          <h3 className="text-lg font-semibold mb-4">Details</h3>
          <dl className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <dt className="text-gray-500">Status</dt>
              <dd className="text-white capitalize">{analysis.status}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Language</dt>
              <dd className="text-white">{analysis.language || "Auto-detect"}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Created</dt>
              <dd className="text-white">{new Date(analysis.created_at).toLocaleString()}</dd>
            </div>
            <div>
              <dt className="text-gray-500">Completed</dt>
              <dd className="text-white">
                {analysis.completed_at ? new Date(analysis.completed_at).toLocaleString() : "—"}
              </dd>
            </div>
          </dl>
        </div>
      </main>
    </div>
  );
}
