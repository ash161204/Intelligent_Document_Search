import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the UI calls /api/..., which Vite forwards to the FastAPI server (no CORS needed).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_PROXY_TARGET || "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
