/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    // Browser can call same-origin /api/* ; Next proxies to Hub API.
    const target = (
      process.env.API_INTERNAL_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      "http://api:8000"
    ).replace(/\/$/, "");
    return [
      { source: "/api/:path*", destination: `${target}/api/:path*` },
      { source: "/health", destination: `${target}/health` },
    ];
  },
};

export default nextConfig;
