import path from "node:path";

/** @type {import('next').NextConfig} */
const nextConfig = {
  // The repo root has an older lockfile; this folder is the app.
  outputFileTracingRoot: path.resolve(import.meta.dirname),
};

export default nextConfig;
