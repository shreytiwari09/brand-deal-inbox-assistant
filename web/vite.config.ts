import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Relative paths, so the built page works at any address.
export default defineConfig({ base: "./", plugins: [react()] });
