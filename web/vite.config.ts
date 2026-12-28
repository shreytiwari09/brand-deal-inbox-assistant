import { copyFileSync, mkdirSync } from "node:fs";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// Pyodide's core files, served from our own site. The live engine loads them only when it is used.
const PYODIDE_FILES = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];

const pyodide = (): Plugin => ({
  name: "copy-pyodide",
  // Before Vite looks through public/, both in dev and in the build.
  config() {
    mkdirSync(new URL("./public/pyodide/", import.meta.url), { recursive: true });
    for (const file of PYODIDE_FILES) {
      copyFileSync(
        new URL(`./node_modules/pyodide/${file}`, import.meta.url),
        new URL(`./public/pyodide/${file}`, import.meta.url),
      );
    }
  },
});

// Relative paths, so the built page works at any address.
export default defineConfig({
  base: "./",
  plugins: [react(), pyodide()],
  worker: { format: "es" },
  // The dev server also reads the Python code, which lives beside this folder.
  server: { fs: { allow: [".", "../dealdesk"] } },
});
