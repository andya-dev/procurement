import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: process.env.VITE_BASE_PATH || "/",
  plugins: [react(), tailwindcss()],
  server: {
    port: 5175,
    proxy: {
      "/route": "http://127.0.0.1:8010",
      "/compare": "http://127.0.0.1:8010",
      "/v1": "http://127.0.0.1:8010",
      "/router": "http://127.0.0.1:8010",
    },
  },
});
