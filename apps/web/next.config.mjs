/** @type {import('next').NextConfig} */
const API_URL = process.env.C2C_API_URL || "http://127.0.0.1:8000";

const nextConfig = {
  reactStrictMode: true,
  experimental: {
    // The rewrite proxy aborts upstream requests after 30s of socket
    // inactivity by default. Large (up to 2 GB) video uploads need headroom:
    // the socket goes idle while the API streams the body to disk and probes
    // it. 10 minutes keeps slow links safe without ever leaking a stuck
    // request for long. (0 is not possible — the code falls back to 30s.)
    proxyTimeout: 600000,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${API_URL}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
