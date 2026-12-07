import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import "./styles.css";
import App from "./App.tsx";
import { queryClient } from "./lib/queryClient";
import { ThemeProvider } from "./lib/theme";
import { ToastProvider } from "./lib/toast";
import { AuthProvider } from "./lib/auth";
import { CartProvider } from "./lib/cart";
import { reportClientError } from "./lib/errorReporting";
import torusLogo from "./assets/torus-vortex-bright.png";

if (typeof window !== "undefined") {
  window.addEventListener("error", (event) => {
    if (!event.message) return;
    reportClientError({
      message: event.message,
      stack: event.error instanceof Error ? event.error.stack : undefined,
      error_code: "WINDOW_ERROR",
    });
  });

  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason;
    if (reason instanceof Error && reason.name === "AbortError") return;
    const msg =
      reason instanceof Error ? reason.message : String(reason || "Unhandled promise rejection");
    reportClientError({
      message: msg,
      stack: reason instanceof Error ? reason.stack : undefined,
      error_code: "UNHANDLED_REJECTION",
    });
  });
}

// Match the centered square crop used by the header for the browser tab.
const favicon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
if (favicon) {
  const image = new Image();
  image.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = 64;
    canvas.height = 64;
    const context = canvas.getContext("2d");
    if (!context) return;

    const size = Math.min(image.naturalWidth, image.naturalHeight);
    context.drawImage(
      image,
      (image.naturalWidth - size) / 2,
      (image.naturalHeight - size) / 2,
      size,
      size,
      0,
      0,
      canvas.width,
      canvas.height,
    );
    favicon.href = canvas.toDataURL("image/png");
  };
  image.src = torusLogo;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <CartProvider>
              <App />
            </CartProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
);
