const BASE = import.meta.env.VITE_API_URL ?? "/api";

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(BASE + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new Error("Cannot reach the API. Is the backend running?");
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      body?.error?.message ||
      (Array.isArray(body?.detail) ? body.detail.map((d) => d.msg).join("; ") : body?.detail) ||
      `Request failed (${response.status})`;
    throw new Error(message);
  }
  return body;
}

export const api = {
  health: () => request("/health"),
  categories: () => request("/documents/categories"),
  list: () => request("/documents?limit=100"),
  get: (id) => request(`/documents/${id}`),
  search: ({ q, mode, category, limit = 10 }) => {
    const params = new URLSearchParams({ q, mode, limit: String(limit) });
    if (category) params.set("category", category);
    return request(`/documents/search?${params}`);
  },
  ask: ({ query, category, rerank, useLlm, limit = 5 }) =>
    request("/query", {
      method: "POST",
      body: JSON.stringify({ query, limit, rerank, use_llm: useLlm, ...(category ? { category } : {}) }),
    }),
};
