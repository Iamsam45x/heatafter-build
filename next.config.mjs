/** @type {import('next').NextConfig} */
const nextConfig = {
  // React-Leaflet 5 / Leaflet 1.9 cannot safely replay map effects in React Strict Mode.
  reactStrictMode: false,
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN || "http://127.0.0.1:8000"}/api/:path*`,
      },
    ]
  },
}

export default nextConfig
