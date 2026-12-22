export interface User {
  id: number;
  email: string | null; // null: a guest
}

export interface Manual {
  id: string;
  title: string;
  page_count: number;
  status: "processing" | "ready" | "failed";
  error: string | null;
  created_at: string;
  sample: { credit: string; source: string | null; examples: string[] } | null; // set for the manuals everyone can use
}

export interface PageResult {
  page: number;
  heading: string;
  text: string;
  match: "strong" | "possible" | "weak";
  matched_words: string[];
}

export interface GuideMessage {
  role: "user" | "assistant";
  text: string;
  kind: "step" | "question" | "answer" | "technician" | "not_covered" | null;
  quick_replies: string[];
  sources: { page: number; heading: string; text: string }[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function send(path: string, options: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message =
      body?.error?.message ??
      (Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join(". ") : null) ??
      (response.status === 413 ? "This file is too large." : "Something went wrong. Please try again.");
    throw new ApiError(response.status, message);
  }
  return response;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await send(path, options);
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Guided help answers with one JSON object per line: progress while it works, then the reply. */
async function guide(path: string, text: string, onProgress: (text: string) => void): Promise<{ chat_id: string; message: GuideMessage }> {
  const response = await send(path, json("POST", { text }));
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) throw new ApiError(0, "The connection was lost. Please try again.");
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop()!;
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.type === "progress") onProgress(event.text);
      else if (event.type === "error") throw new ApiError(0, event.message);
      else return event;
    }
  }
}

const json = (method: string, body: unknown, signal?: AbortSignal): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export const api = {
  health: () => request<{ guided_help: boolean }>("/health"),
  me: () => request<User>("/auth/me"),
  signUp: (email: string, password: string) => request<User>("/auth/signup", json("POST", { email, password })),
  logIn: (email: string, password: string) => request<User>("/auth/login", json("POST", { email, password })),
  startAsGuest: () => request<User>("/auth/guest", { method: "POST" }),
  logOut: () => request<void>("/auth/logout", { method: "POST" }),
  deleteAccount: () => request<void>("/auth/me", { method: "DELETE" }),

  manuals: () => request<Manual[]>("/manuals"),
  manual: (id: string) => request<Manual>(`/manuals/${id}`),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Manual>("/manuals", { method: "POST", body: form });
  },
  rename: (id: string, title: string) => request<Manual>(`/manuals/${id}`, json("PATCH", { title })),
  remove: (id: string) => request<void>(`/manuals/${id}`, { method: "DELETE" }),
  search: (id: string, query: string, signal?: AbortSignal) =>
    request<{ results: PageResult[] }>(`/manuals/${id}/search`, json("POST", { query }, signal)),
  chat: (id: string) => request<{ id: string; messages: GuideMessage[] }>(`/chats/${id}`),
  guide,
};

export const pageImage = (id: string, page: number) => `/api/manuals/${id}/pages/${page}`;
export const messageOf = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
