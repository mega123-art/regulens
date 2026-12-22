import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react()],
  // `npm run dev` serves the page itself and passes these two on to the API
  server: { proxy: { "/query": api, "/documents": api } },
});
