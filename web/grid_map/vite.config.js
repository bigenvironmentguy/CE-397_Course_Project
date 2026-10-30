/*
vite.config.js: how does Vite turn web/grid_map/ into one HTML file?

Where it sits in the pipeline (PLAN.md section 6):
    web/grid_map/  ->  npm run build  ->  web/grid_map/dist/index.html  ->  grid_map.py adds the data
    npm run dev and npm run build (run from the grid-model folder) both read this file.

Reads:
    index.html and src/ in this folder; under npm run dev, also output/grid_map.json (served, never bundled)

Writes:
    dist/index.html (npm run build only): React, Leaflet, our code and styles in one file, data marker still empty
*/

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteSingleFile } from "vite-plugin-singlefile";





// SECTION 1 - THE BUILD SETTINGS -------------------------------------------------------------
// react() lets Vite read JSX; viteSingleFile() puts every script and style inside index.html.
// publicDir: npm run dev serves the files in output/ at the page's root, so dev mode can fetch
// /grid_map.json; copyPublicDir: false keeps that 1.3 MB file out of dist/ (grid_map.py adds it).
// appType "mpa": a missing file gives 404, not the page itself, so main.jsx can tell it is missing.
export default defineConfig({
    plugins: [react(), viteSingleFile()],
    publicDir: "../../output",
    build: { copyPublicDir: false, outDir: "built" },
    appType: "mpa",
});
