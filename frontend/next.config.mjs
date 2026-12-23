/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  // Without these, `next dev` writes an AGENTS.md into the project.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
    serverActions: {
      allowedOrigins: ['localhost:3000', 'localhost:3001'],
    },
  },
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'X-XSS-Protection', value: '1; mode=block' },
        ],
      },
    ]
  },
}

export default nextConfig
