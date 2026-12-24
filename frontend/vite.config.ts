import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 개발 시 /api, /health 를 FastAPI(8000)로 프록시. 빌드 산출물은 dist/ → FastAPI가 정적 서빙.
// 로컬 DB 없이 화면만 볼 때는 API_TARGET=https://click.tburn.biz 처럼 다른 서버를 가리킬 수 있다.
const target = process.env.API_TARGET ?? "http://localhost:8000";
const proxy = Object.fromEntries(["/api", "/health", "/go"].map((p) => [p, { target, changeOrigin: true }]));

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy },
  preview: { port: 4173, proxy },
  // three.js 는 3D 장면이 필요할 때만 따로 내려받는 청크라 크기 경고 기준을 올린다.
  build: { outDir: "dist", chunkSizeWarningLimit: 700 },
});
