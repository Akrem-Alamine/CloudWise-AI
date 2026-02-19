const API_BASE = "/api/v1";

async function request(path: string, options: RequestInit = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("access_token") : null;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    if (typeof window !== "undefined") {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      window.location.href = "/auth";
    }
  }
  return res;
}

export async function healthCheck() {
  const res = await request("/health");
  return res.json();
}

export async function register(email: string, password: string, fullName: string) {
  const res = await request("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password, full_name: fullName }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Registration failed");
  }
  return res.json();
}

export async function login(email: string, password: string) {
  const res = await request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Login failed");
  }
  const data = await res.json();
  localStorage.setItem("access_token", data.access_token);
  localStorage.setItem("refresh_token", data.refresh_token);
  return data;
}

export async function getMe() {
  const res = await request("/user/me");
  if (!res.ok) throw new Error("Failed to get user");
  return res.json();
}

export async function getAnalyses(page = 1) {
  const res = await request(`/analysis?page=${page}`);
  if (!res.ok) throw new Error("Failed to get analyses");
  return res.json();
}

export async function getAnalysis(id: string) {
  const res = await request(`/analysis/${id}`);
  if (!res.ok) throw new Error("Failed to get analysis");
  return res.json();
}

export async function getAnalysisReport(id: string) {
  const res = await request(`/analysis/${id}/report`);
  if (!res.ok) return null;
  return res.json();
}

export async function uploadAnalysis(data: {
  title: string;
  description?: string;
  language?: string;
  repository_url?: string;
  file?: File;
}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("access_token") : null;
  const formData = new FormData();
  formData.append("title", data.title || "Untitled Analysis");
  formData.append("description", data.description || "");
  formData.append("repository_url", data.repository_url || "");
  formData.append("language", data.language || "");
  if (data.file) {
    formData.append("file", data.file);
  }

  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}/analysis/upload`, {
    method: "POST",
    headers,
    body: formData,
  });

  if (res.status === 401) {
    if (typeof window !== "undefined") {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      window.location.href = "/auth";
    }
  }
  if (!res.ok) {
    const err = await res.json();
    throw new Error(err.detail || "Upload failed");
  }
  return res.json();
}

export function logout() {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  window.location.href = "/auth";
}

export function isAuthenticated() {
  return typeof window !== "undefined" && !!localStorage.getItem("access_token");
}
