import react from "@vitejs/plugin-react";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const di = (p: string) => fileURLToPath(new URL(p, import.meta.url));
const server = process.env.PITWALL_SERVER ?? "127.0.0.1:8100";

// 5173, 8000, dan 20777 milik aplikasi lama; web pit wall di 5180, server pit wall di 8100.
export default defineConfig({
  base: "./",
  // replay dari balapan asli hanya ada di komputer pemiliknya, tidak ikut disebarkan
  define: { __REKAMAN__: JSON.stringify(!process.env.PITWALL_TANPA_REKAMAN && existsSync(di("./public/replay/rekaman.json.gz"))) },
  plugins: [react()],
  resolve: {
    alias: { "@lama": di("../../frontend/src") },
    // komponen dashboard lama memakai satu-satunya salinan React dan uPlot milik proyek ini
    dedupe: ["react", "react-dom", "uplot"],
  },
  server: {
    port: Number(process.env.PITWALL_PORT ?? 5180), strictPort: true, host: "localhost",
    fs: { allow: [di("."), di("../../frontend/src"), di("../aksi")] },
    proxy: { "/api": `http://${server}`, "/pitwall": `http://${server}`, "/ws": { target: `ws://${server}`, ws: true } },
  },
  preview: { port: 5180, strictPort: true },
  build: { ...(process.env.PITWALL_KELUAR ? { outDir: process.env.PITWALL_KELUAR, emptyOutDir: true } : {}), chunkSizeWarningLimit: 1800 },
});
