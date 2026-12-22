import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Use the running Python demo for both calculations and the current data version.
const proxy = {
  "/api/": "http://127.0.0.1:8765",
  "/calculators/": "http://127.0.0.1:8765",
  "/data/": "http://127.0.0.1:8765",
};

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
