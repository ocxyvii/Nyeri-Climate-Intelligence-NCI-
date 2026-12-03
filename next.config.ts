import type { NextConfig } from "next";

/**
 * Baseline security headers. A Content-Security-Policy is deliberately not set
 * here yet: MapLibre GL injects inline styles and worker blobs, so the policy has
 * to be designed and tested against the real map stack (docs/SECURITY_REQUIREMENTS.md).
 */
/**
 * Development and production must never write to the same output directory.
 *
 * `next dev` and `next build` both used `.next/`, so running a build while a dev
 * server was up replaced the chunks the dev server was serving: every route
 * then failed with `Cannot find module './<hash>.js'` until the dev server was
 * restarted. Dev now writes `.next-dev/` and build/start keep `.next/`, so the
 * two can run at the same time and neither can corrupt the other.
 *
 * `next start` inherits production defaults, so it reads `.next/` from the last
 * build, and `next dev` sets NODE_ENV=development, so it reads `.next-dev/`.
 */
const isDev = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  distDir: isDev ? ".next-dev" : ".next",
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=(), payment=()",
          },
          { key: "X-DNS-Prefetch-Control", value: "off" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          {
            key: "Strict-Transport-Security",
            value: "max-age=31536000; includeSubDomains",
          },
          {
            // Report-only until the MapLibre worker/style requirements have
            // been exercised on the deployed origin. This is not enforcement.
            key: "Content-Security-Policy-Report-Only",
            value:
              "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; connect-src 'self' https:; worker-src 'self' blob:; font-src 'self'; frame-ancestors 'none'; base-uri 'self'",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
