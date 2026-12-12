import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: forward API calls to uvicorn on :8000. Prod: FastAPI serves dist/ itself.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "^/(transcribe|report|verify|export|samples)": "http://localhost:8000" } },
});
