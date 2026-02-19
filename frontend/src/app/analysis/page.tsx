"use client";
import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { uploadAnalysis } from "@/lib/api";
import Link from "next/link";

type InputMode = "zip" | "repo";

export default function NewAnalysis() {
  const router = useRouter();
  const [mode, setMode] = useState<InputMode>("zip");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped && dropped.name.toLowerCase().endsWith(".zip")) {
      setFile(dropped);
      setError("");
    } else {
      setError("Please drop a ZIP file");
    }
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    if (selected) {
      if (!selected.name.toLowerCase().endsWith(".zip")) {
        setError("Only ZIP files are supported");
        return;
      }
      setFile(selected);
      setError("");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (mode === "zip" && !file) {
      setError("Please upload a ZIP file containing your code");
      return;
    }
    if (mode === "repo" && !repoUrl.trim()) {
      setError("Please provide a repository URL");
      return;
    }

    setLoading(true);
    try {
      const result = await uploadAnalysis({
        title: title || "Untitled Analysis",
        description,
        language,
        repository_url: mode === "repo" ? repoUrl : undefined,
        file: mode === "zip" ? file! : undefined,
      });
      router.push(`/analysis/${result.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen">
      <nav className="border-b border-gray-800 bg-gray-900/80 backdrop-blur sticky top-0 z-10">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center gap-4">
          <Link href="/dashboard" className="text-gray-400 hover:text-white transition">
            &larr; Back
          </Link>
          <h1 className="text-xl font-bold">New Analysis</h1>
        </div>
      </nav>

      <main className="max-w-5xl mx-auto px-6 py-8">
        {error && (
          <div className="mb-6 p-4 bg-red-900/30 border border-red-800 rounded-lg text-red-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm text-gray-400 mb-1">Title</label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-4 py-3 bg-gray-900 border border-gray-700 rounded-lg text-white focus:outline-none focus:border-blue-500"
                placeholder="My Project Analysis"
              />
            </div>
            <div>
              <label className="block text-sm text-gray-400 mb-1">Language (auto-detected if empty)</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full px-4 py-3 bg-gray-900 border border-gray-700 rounded-lg text-white focus:outline-none focus:border-blue-500"
              >
                <option value="">Auto-detect</option>
                <option value="python">Python</option>
                <option value="javascript">JavaScript</option>
                <option value="typescript">TypeScript</option>
                <option value="java">Java</option>
                <option value="go">Go</option>
                <option value="rust">Rust</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-sm text-gray-400 mb-1">Description (optional)</label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full px-4 py-3 bg-gray-900 border border-gray-700 rounded-lg text-white focus:outline-none focus:border-blue-500"
              placeholder="Brief description of the project"
            />
          </div>

          {/* Input Mode Tabs */}
          <div>
            <div className="flex gap-2 mb-4">
              <button
                type="button"
                onClick={() => setMode("zip")}
                className={`px-5 py-2.5 rounded-lg font-medium text-sm transition ${
                  mode === "zip"
                    ? "bg-blue-600 text-white"
                    : "bg-gray-800 text-gray-400 hover:text-white"
                }`}
              >
                Upload ZIP File
              </button>
              <button
                type="button"
                onClick={() => setMode("repo")}
                className={`px-5 py-2.5 rounded-lg font-medium text-sm transition ${
                  mode === "repo"
                    ? "bg-blue-600 text-white"
                    : "bg-gray-800 text-gray-400 hover:text-white"
                }`}
              >
                GitHub / GitLab URL
              </button>
            </div>

            {mode === "zip" && (
              <div
                onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                className={`border-2 border-dashed rounded-xl p-12 text-center transition cursor-pointer ${
                  dragOver
                    ? "border-blue-500 bg-blue-500/10"
                    : file
                    ? "border-green-600 bg-green-900/10"
                    : "border-gray-700 hover:border-gray-500"
                }`}
                onClick={() => document.getElementById("file-input")?.click()}
              >
                <input
                  id="file-input"
                  type="file"
                  accept=".zip"
                  onChange={handleFileChange}
                  className="hidden"
                />
                {file ? (
                  <div>
                    <div className="text-green-400 text-lg font-medium mb-1">{file.name}</div>
                    <div className="text-gray-400 text-sm">
                      {(file.size / (1024 * 1024)).toFixed(2)} MB
                    </div>
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); setFile(null); }}
                      className="mt-3 text-sm text-red-400 hover:text-red-300 transition"
                    >
                      Remove file
                    </button>
                  </div>
                ) : (
                  <div>
                    <div className="text-gray-300 text-lg mb-2">
                      Drop your ZIP file here
                    </div>
                    <div className="text-gray-500 text-sm">
                      or click to browse — ZIP files up to 50MB
                    </div>
                  </div>
                )}
              </div>
            )}

            {mode === "repo" && (
              <div>
                <input
                  type="url"
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  className="w-full px-4 py-3 bg-gray-900 border border-gray-700 rounded-lg text-white focus:outline-none focus:border-blue-500 font-mono"
                  placeholder="https://github.com/username/repository"
                />
                <p className="mt-2 text-sm text-gray-500">
                  Supports public GitHub and GitLab repositories. The repo will be cloned and analyzed.
                </p>
              </div>
            )}
          </div>

          <div className="flex gap-4">
            <button
              type="submit"
              disabled={loading}
              className="px-8 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-800 disabled:cursor-not-allowed rounded-lg font-medium transition"
            >
              {loading ? (
                <span className="flex items-center gap-2">
                  <span className="animate-spin rounded-full h-4 w-4 border-b-2 border-white" />
                  {mode === "repo" ? "Cloning & Analyzing..." : "Uploading & Analyzing..."}
                </span>
              ) : (
                "Run Analysis"
              )}
            </button>
            <Link
              href="/dashboard"
              className="px-8 py-3 bg-gray-800 hover:bg-gray-700 rounded-lg font-medium transition"
            >
              Cancel
            </Link>
          </div>
        </form>

        {/* Info Cards */}
        <div className="mt-12 grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
            <div className="text-blue-400 font-semibold mb-2">7 Quality Pillars</div>
            <p className="text-sm text-gray-400">
              Security, Maintainability, Scalability, Observability, Testability, Modularity, Efficiency
            </p>
          </div>
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
            <div className="text-purple-400 font-semibold mb-2">6 AI Agents</div>
            <p className="text-sm text-gray-400">
              Planner, Security Analyst, Best Practices Auditor, Cloud Advisor, Critic, Report Generator
            </p>
          </div>
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
            <div className="text-green-400 font-semibold mb-2">3 Cloud Providers</div>
            <p className="text-sm text-gray-400">
              AWS, Google Cloud, and Azure comparison with cost estimates and deployment guides
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
