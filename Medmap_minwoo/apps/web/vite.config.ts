import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const webDirectory = path.dirname(fileURLToPath(import.meta.url));
const certificateDirectory = path.resolve(webDirectory, "../../local-cache/mobile-https");
const certificatePath = path.join(certificateDirectory, "server-cert.pem");
const keyPath = path.join(certificateDirectory, "server-key.pem");
const https = process.env.MEDMAP_USE_HTTPS !== "0" &&
  existsSync(certificatePath) && existsSync(keyPath)
  ? { cert: readFileSync(certificatePath), key: readFileSync(keyPath) }
  : undefined;

export default defineConfig({
  plugins: [react()],
  server: {
    // Only this PC by default; scripts/run_web_mobile.ps1 and run_web_desktop.ps1 -Lan open it to the Wi-Fi for phone tests.
    host: process.env.MEDMAP_HOST ?? "127.0.0.1",
    https,
    allowedHosts: [".trycloudflare.com"],
    proxy: {
      "/v1": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000"
    }
  }
});
