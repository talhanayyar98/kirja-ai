/**
 * Next.js configuration for the Kirje frontend.
 *
 * The scaffold's `cacheComponents` and `partialPrefetching` flags were removed on
 * purpose: they control server-side caching and prerendering of data, but this app
 * fetches nothing on the server (the browser calls the API directly), and nothing
 * derived from a user's letter should ever be cached server-side.
 */
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // A self-contained server bundle (.next/standalone) keeps the Docker image small.
  output: "standalone",
  // Tailwind CSS v4 is compiled through its Turbopack loader (no PostCSS config needed).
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
