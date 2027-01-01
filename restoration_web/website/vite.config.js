import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// "npm run dev" shows the website at http://localhost:5173 and passes every /api request
// to the Python server, which must be running at port 8000.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8000" } },
});
