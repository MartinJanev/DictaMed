import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "^/(transcribe|report|verify|export|samples|document)(?:[/?]|$)": "http://127.0.0.1:8000" } },
  build: { outDir: "dist-clinical", rolldownOptions: { input:["index.html","clinical.html"] } }
})
