import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  basePath: "/askmycity-next",
  serverExternalPackages: ["better-sqlite3"],
};

export default nextConfig;
