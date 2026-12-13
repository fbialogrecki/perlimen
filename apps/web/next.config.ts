import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const nextConfig: NextConfig = {
  output: "standalone",
  // An unrelated ancestor lockfile must not change the standalone server path.
  outputFileTracingRoot: __dirname,
  turbopack: { root: __dirname },
  reactCompiler: true,
  // The media API already provides sized WebP files and checks session cookies.
  // Request them directly instead of passing them through a second image cache.
  images: { unoptimized: true },
  outputFileTracingExcludes: {
    "next-server": ["**/node_modules/sharp/**/*", "**/node_modules/@img/**/*"],
  },
  // Change the font directory version whenever its contents change.
  async headers() {
    return [
      {
        source: "/fonts/v1/:file.woff2",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
    ];
  },
  logging: {
    // These incoming URLs contain single-use credentials.
    incomingRequests: { ignore: [/^\/(?:reset-password|verify-email)\/?(?:\?|$)/] },
  },
  // Next dev persists raw console output for MCP unless it is disabled here.
  ...(process.env.PERLIMEN_LITE_BFF_LOG && { experimental: { mcpServer: false } }),
};

export default withNextIntl(nextConfig);
