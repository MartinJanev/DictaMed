// Separate entry for the signed-off demo. Avoid proxying /report.html to the API.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "^/(samples|report|verify|export)(?:\\?|$)": "http://127.0.0.1:8000" },
  },
  build: {
    outDir: "dist-member2",
    rolldownOptions: { input: "report.html" },
  },
});
