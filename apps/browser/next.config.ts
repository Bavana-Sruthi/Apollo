import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Everything here runs in the browser, so `next build` makes plain files (in `out`) that NEXUS serves
  // itself. No Node is needed to run ELSEWHERE. See docs/polaris-spec.md.
  output: "export",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
