import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  transpilePackages: ["@archon/api-client", "@archon/ui"],
  poweredByHeader: false,
};

export default nextConfig;
