// Floating launcher for the customer chatbot. The panel itself is lazy-loaded on first open
// so the storefront entry bundle stays small.
import { lazy, Suspense, useState } from "react";
import { Bot, MessageCircle } from "lucide-react";
import { useLocation } from "react-router-dom";
import { useFeatures } from "../../api/features";
import { DisabledFeature } from "../../disabledFeature";

const ChatPanel = lazy(() => import("./ChatPanel"));

export const CHATBOT_DISABLED_NOTE = "Trợ lý ảo chưa được cấu hình";

export function ChatWidget() {
  const { pathname } = useLocation();
  const features = useFeatures();
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);

  if (pathname.startsWith("/admin") || pathname.startsWith("/staff")) return null;
  if (features.isLoading) return null;

  if (!features.data?.chatbot) {
    return (
      <div className="chat-launcher-wrap">
        <DisabledFeature className="chat-launcher chat-launcher-disabled" note={CHATBOT_DISABLED_NOTE} title={CHATBOT_DISABLED_NOTE}>
          <span className="chat-launcher-label">
            <Bot size={20} aria-hidden="true" />
          </span>
        </DisabledFeature>
      </div>
    );
  }

  return (
    <div className="chat-launcher-wrap">
      {loaded && (
        <Suspense fallback={null}>
          <ChatPanel open={open} onClose={() => setOpen(false)} />
        </Suspense>
      )}
      {!open && (
        <button
          type="button"
          className="chat-launcher"
          aria-label="Trợ lý 22Tech"
          title="Trợ lý 22Tech"
          aria-haspopup="dialog"
          aria-expanded={open}
          onClick={() => {
            setLoaded(true);
            setOpen(true);
          }}
        >
          <MessageCircle size={20} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
