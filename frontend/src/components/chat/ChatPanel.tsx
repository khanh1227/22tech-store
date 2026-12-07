import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import { Bot, Info, Send, Trash2, X } from "lucide-react";
import { streamChat, type ChatMessage, type ChatProductCard } from "../../api/chat";
import { useAuth } from "../../lib/auth";
import { formatVnd } from "../../lib/formatters";
import { ChatMarkdown } from "./ChatMarkdown";

export const CHAT_STORAGE_KEY = "httt01_chat_v1";
export const CHAT_MAX_CHARS = 1000;
export const CHAT_DISCLAIMER = "Trợ lý AI có thể nhầm — giá và tồn kho chính xác xem tại trang sản phẩm.";
const HISTORY_SENT = 20;

interface UiMessage extends ChatMessage {
  products?: ChatProductCard[];
  error?: boolean;
}

interface Stored {
  owner: string | null;
  messages: UiMessage[];
}

function loadHistory(owner: string | null): UiMessage[] {
  try {
    const raw = sessionStorage.getItem(CHAT_STORAGE_KEY);
    if (!raw) return [];
    const data = JSON.parse(raw) as Stored;
    return data.owner === owner && Array.isArray(data.messages) ? data.messages : [];
  } catch {
    return [];
  }
}

function priceText(p: ChatProductCard): string {
  if (p.price_min_vnd == null) return "Liên hệ";
  if (p.price_max_vnd != null && p.price_max_vnd !== p.price_min_vnd) {
    return `${formatVnd(p.price_min_vnd)} – ${formatVnd(p.price_max_vnd)}`;
  }
  return formatVnd(p.price_min_vnd);
}

export default function ChatPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { token, user } = useAuth();
  const owner = user?.id ?? null;
  const [messages, setMessages] = useState<UiMessage[]>(() => loadHistory(owner));
  const [historyOwner, setHistoryOwner] = useState<string | null>(owner);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [lastQuestion, setLastQuestion] = useState<string | null>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  // A different account (login / logout) never sees the previous conversation.
  if (historyOwner !== owner) {
    setHistoryOwner(owner);
    setMessages(loadHistory(owner));
  }

  useEffect(() => {
    try {
      sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify({ owner, messages } satisfies Stored));
    } catch {
      // storage full / disabled: keep in memory only
    }
  }, [owner, messages]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  // Jump to the newest message when the panel (re)opens and whenever messages change.
  useEffect(() => {
    if (open) listRef.current?.scrollTo?.({ top: listRef.current.scrollHeight });
  }, [open, messages]);

  useEffect(() => () => abortRef.current?.abort(), []);

  async function send(question: string) {
    const text = question.trim().slice(0, CHAT_MAX_CHARS);
    if (!text || busy) return;
    const base = messages.filter((m) => !m.error);
    const history: ChatMessage[] = [...base, { role: "user" as const, content: text }]
      .map(({ role, content }) => ({ role, content }))
      .filter((m) => m.content)
      .slice(-HISTORY_SENT);
    setMessages([...base, { role: "user", content: text }, { role: "assistant", content: "" }]);
    setInput("");
    setBusy(true);
    setLastQuestion(text);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    const patchLast = (fn: (m: UiMessage) => UiMessage) =>
      setMessages((prev) => [...prev.slice(0, -1), fn(prev[prev.length - 1])]);
    try {
      await streamChat(
        history,
        token,
        (event) => {
          if (event.type === "delta") patchLast((m) => ({ ...m, content: m.content + event.text }));
          else if (event.type === "products")
            patchLast((m) => ({ ...m, products: [...(m.products ?? []), ...event.products] }));
          else if (event.type === "error") patchLast((m) => ({ ...m, content: event.message, error: true }));
        },
        ctrl.signal,
      );
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      patchLast((m) => ({
        ...m,
        content: (err as Error).message || "Trợ lý ảo đang gặp sự cố, vui lòng thử lại sau.",
        error: true,
      }));
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  // On desktop the panel floats beside the page, so it stays open while the shopper browses.
  // On phones it covers the screen, so following a product link closes it (history is kept).
  function onNavigate() {
    if (window.matchMedia?.("(max-width: 640px)").matches) onClose();
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(input);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(input);
    }
  }

  function clear() {
    abortRef.current?.abort();
    setMessages([]);
    setBusy(false);
    inputRef.current?.focus();
  }

  if (!open) return null;
  const last = messages[messages.length - 1];

  return (
    <section
      className="chat-panel"
      role="dialog"
      aria-modal="false"
      aria-labelledby="chat-title"
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
      }}
    >
      <header className="chat-header">
        <h2 id="chat-title" className="chat-title">
          <Bot size={18} aria-hidden="true" /> Trợ lý 22Tech
        </h2>
        <div className="chat-header-actions">
          <button type="button" className="chat-icon-btn" onClick={clear} aria-label="Xoá hội thoại" title="Xoá hội thoại">
            <Trash2 size={16} aria-hidden="true" />
          </button>
          <button type="button" className="chat-icon-btn" onClick={onClose} aria-label="Đóng trợ lý" title="Đóng">
            <X size={16} aria-hidden="true" />
          </button>
        </div>
      </header>

      <div className="chat-messages" ref={listRef} aria-live="polite" aria-relevant="additions text">
        {messages.length === 0 && (
          <div className="chat-empty">
            <p>Xin chào! Mình có thể giúp bạn tìm sản phẩm, xem phí giao hàng hoặc tra cứu đơn hàng.</p>
            <p className="chat-empty-note">
              <Info size={14} aria-hidden="true" /> {CHAT_DISCLAIMER}
            </p>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg chat-msg-${m.role}${m.error ? " chat-msg-error" : ""}`}>
            <span className="sr-only">{m.role === "user" ? "Bạn: " : "Trợ lý: "}</span>
            {m.content ? (
              m.role === "assistant" && !m.error ? (
                <div className="chat-text">
                  <ChatMarkdown text={m.content} onNavigate={onNavigate} />
                </div>
              ) : (
                <p className="chat-text">{m.content}</p>
              )
            ) : (
              busy && i === messages.length - 1 && <p className="chat-typing">Đang trả lời…</p>
            )}
            {m.products && m.products.length > 0 && (
              <ul className="chat-products">
                {m.products.map((p) => (
                  <li key={p.id}>
                    <Link to={p.url} className="chat-product" onClick={onNavigate}>
                      {p.image_url && <img src={p.image_url} alt="" width={48} height={48} loading="lazy" />}
                      <span>
                        <span className="chat-product-name">{p.name}</span>
                        <span className="chat-product-price">{priceText(p)}</span>
                        <span className={`chat-product-stock${p.in_stock ? "" : " is-out"}`}>
                          {p.in_stock ? "Còn hàng" : "Hết hàng"} · Xem chi tiết
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
        {last?.error && lastQuestion && !busy && (
          <button type="button" className="btn btn-sm chat-retry" onClick={() => void send(lastQuestion)}>
            Thử lại
          </button>
        )}
      </div>

      <form className="chat-form" onSubmit={onSubmit}>
        <label htmlFor="chat-input" className="sr-only">
          Câu hỏi cho trợ lý
        </label>
        <div className="chat-input-wrap">
          <textarea
            id="chat-input"
            ref={inputRef}
            rows={2}
            value={input}
            maxLength={CHAT_MAX_CHARS}
            placeholder="Ví dụ: laptop văn phòng dưới 15 triệu"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
          />
          {input.length >= CHAT_MAX_CHARS - 100 && (
            <span className="chat-counter" aria-live="polite">
              {input.length}/{CHAT_MAX_CHARS}
            </span>
          )}
        </div>
        <button
          type="submit"
          className="chat-send"
          disabled={busy || !input.trim()}
          aria-label="Gửi"
          title="Gửi (Enter)"
        >
          <Send size={18} aria-hidden="true" />
        </button>
      </form>
    </section>
  );
}
