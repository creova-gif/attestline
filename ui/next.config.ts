import type { NextConfig } from "next";

// STATIC_EXPORT=1 produces a fully static `out/` for GitHub Pages
// (marketing pages). The dynamic /api proxy is excluded by the Pages
// workflow, which stashes ui/app/api for the export build.
const nextConfig: NextConfig = process.env.STATIC_EXPORT
  ? { output: "export", basePath: "/attestline" }
  : {};

export default nextConfig;
