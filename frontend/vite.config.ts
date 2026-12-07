import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { env } from "node:process";

const proxyTarget = env.HTTT01_DEV_PROXY_TARGET ?? "http://localhost:8000";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  optimizeDeps: {
    include: ["@hookform/resolvers/zod", "react-hook-form", "zod"],
  },
  server: {
    proxy: {
      "/api": {
        target: proxyTarget,
        changeOrigin: true,
      },
      "/media": {
        target: proxyTarget,
        changeOrigin: true,
      },
    },
  },
});
