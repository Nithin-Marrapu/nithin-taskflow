import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development, requests to /api are forwarded to the FastAPI server,
// so the browser sees one address and no CORS setup is needed.
// In Docker, nginx does the same job (see nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // ws: true also forwards the live-updates WebSocket (/api/ws).
      "/api": { target: process.env.VITE_API_PROXY || "http://localhost:8000", ws: true },
    },
  },
});
