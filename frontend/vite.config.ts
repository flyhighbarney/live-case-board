import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // The browser only talks to Vite; it forwards HTTP and WebSocket to the API.
    proxy: { "/graphql": { target: "http://127.0.0.1:8000", ws: true } },
  },
  test: { environment: "jsdom" },
});
