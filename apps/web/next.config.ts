import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  transpilePackages: ["@archon/api-client", "@archon/cbm-ts", "@archon/engine-3d", "@archon/ui"],
  poweredByHeader: false,
  webpack: (config) => {
    // Konva optionally imports 'canvas' for Node SSR; ignore on client/SSR bundles
    config.externals = [...(Array.isArray(config.externals) ? config.externals : []), { canvas: "canvas" }];
    return config;
  },
};

export default nextConfig;
