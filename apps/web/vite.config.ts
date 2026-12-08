import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// API 주소는 기본 8000. 가짜 모드 확인용 두 번째 서버(예: 8001)는 AUTOTRADE_API=http://127.0.0.1:8001 vite --port 5174
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "AUTOTRADE_");
  return {
    plugins: [react()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: { "/api": env.AUTOTRADE_API ?? "http://127.0.0.1:8000" }, // localhost 쓰지 말 것(::1 해석)
    },
    preview: {
      port: 5173,
      strictPort: true,
    },
  };
});
