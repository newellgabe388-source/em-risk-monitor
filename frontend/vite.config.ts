import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // API_URL lets a preview use another copy of the data.
  server: { proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" } },
});
