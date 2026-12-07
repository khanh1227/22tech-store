// Streaming client for POST /chat (Server-Sent Events).
import { API_BASE, ApiClientError, newRequestId, refreshAccessToken } from "../lib/api";

export type ChatRole = "user" | "assistant";

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface ChatProductCard {
  id: string;
  name: string;
  url: string;
  price_min_vnd: number | null;
  price_max_vnd: number | null;
  in_stock: boolean;
  image_url: string | null;
}

export type ChatEvent =
  | { type: "delta"; text: string }
  | { type: "products"; products: ChatProductCard[] }
  | { type: "done"; usage?: Record<string, number> }
  | { type: "error"; message: string };

async function post(messages: ChatMessage[], token: string | null, signal?: AbortSignal): Promise<Response> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
    "X-Request-ID": newRequestId(),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  return fetch(`${API_BASE}/chat`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify({ messages }),
    signal,
  });
}

/** Parse an SSE byte stream into chat events. Exported for tests. */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: true });
    let sep = buffer.indexOf("\n\n");
    while (sep !== -1) {
      const block = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim())
        .join("");
      if (data) {
        try {
          yield JSON.parse(data) as ChatEvent;
        } catch {
          // ignore malformed chunk
        }
      }
      sep = buffer.indexOf("\n\n");
    }
    if (done) break;
  }
}

/**
 * Send the conversation and call `onEvent` for every streamed event.
 * Retries once with a refreshed access token on 401. Throws ApiClientError for non-200 replies.
 */
export async function streamChat(
  messages: ChatMessage[],
  token: string | null,
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let res = await post(messages, token, signal);
  if (res.status === 401 && token) {
    const refreshed = await refreshAccessToken();
    res = await post(messages, refreshed?.access_token ?? null, signal);
  }
  if (!res.ok || !res.body) {
    const body = (await res.json().catch(() => ({}))) as { error?: { code?: string; message?: string } };
    throw new ApiClientError(
      res.status,
      body.error?.code ?? "UNKNOWN",
      body.error?.message ?? "Trợ lý ảo đang gặp sự cố, vui lòng thử lại sau.",
    );
  }
  for await (const event of readSse(res.body)) {
    onEvent(event);
  }
}
