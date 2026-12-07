import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000" }, // localhost 쓰지 말 것(::1 해석)
  },
  preview: {
    port: 5173,
    strictPort: true,
  },
});
