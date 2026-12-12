import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  experimental: {
    optimizePackageImports: ["lucide-react"],
  },
  async redirects() {
    return [
      { source: "/auth/select", destination: "/", permanent: false },
      // Builder and Rebalancer merged into Plan
      { source: "/builder", destination: "/plan", permanent: true },
      { source: "/rebalancer", destination: "/plan", permanent: true },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8065/portfolio/api/:path*",
      },
      {
        source: "/auth/accounts",
        destination: "http://localhost:8065/api/accounts",
      },
      {
        source: "/auth/create",
        destination: "http://localhost:8065/account/create",
      },
      {
        source: "/auth/select/:id",
        destination: "http://localhost:8065/api/select_account/:id",
      },
      {
        source: "/csv-upload",
        destination: "http://localhost:8065/portfolio/upload",
      },
      {
        source: "/account/export",
        destination: "http://localhost:8065/account/export",
      },
      {
        source: "/auth/logout",
        destination: "http://localhost:8065/api/clear_account",
      },
    ];
  },
};

export default nextConfig;
