import type { NextConfig } from 'next';

// Server-side proxy target (never seen by the browser).
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:5000';
const API_URL = process.env.BACKEND_API_URL || `${BACKEND_URL}/api`;

const nextConfig: NextConfig = {
  poweredByHeader: false,
  distDir: process.env.NEXT_DIST_DIR || '.next',
  async headers() {
    return [
      {
        source: '/(.*)',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          {
            key: 'Permissions-Policy',
            value: 'camera=(self), microphone=(self), display-capture=(self), geolocation=(), payment=(self "https://checkout.razorpay.com" "https://js.stripe.com" "https://checkout.stripe.com"), usb=()',
          },
          { key: 'X-DNS-Prefetch-Control', value: 'on' },
          ...(process.env.NODE_ENV === 'production'
            ? [{ key: 'Strict-Transport-Security', value: 'max-age=31536000; includeSubDomains' }]
            : []),
          // Content-Security-Policy (without per-request nonce; uses 'unsafe-inline' for static prerendering) is emitted by middleware.ts
        ],
      },
    ];
  },
  experimental: {
    optimizePackageImports: [
      'lucide-react',
      'recharts',
      'date-fns',
      '@radix-ui/react-dialog',
      '@radix-ui/react-dropdown-menu',
      '@radix-ui/react-select',
      '@radix-ui/react-tabs',
      '@radix-ui/react-toast',
      '@radix-ui/react-tooltip',
    ],
  },
  compiler: {
    removeConsole: process.env.NODE_ENV === 'production' ? { exclude: ['error', 'warn'] } : false,
  },
  // Minimal server output for the Docker image (docker/Dockerfile.frontend):
  // copies only used chunks + a tiny node server instead of node_modules.
  // Docker image (docker/Dockerfile.frontend) wants a standalone bundle in
  // production. Set NEXT_LOCAL_START=1 to build a regular bundle instead, which
  // is what `next start` (and any plain Node host) expects.
  output:
    process.env.NODE_ENV === 'production' && process.env.NEXT_LOCAL_START !== '1'
      ? 'standalone'
      : undefined,
  // /api/* proxy to Flask. Unused while NEXT_PUBLIC_API_URL points straight at
  // :5000, but setting NEXT_PUBLIC_API_URL=/api makes the browser same-origin
  // (no CORS) behind the frontend container — kept for that deployment.
  async rewrites() {
    return {
      // Keep Socket.IO rewrites ahead of filesystem routing, as before.
      beforeFiles: [
        {
          source: '/socket.io',
          destination: `${BACKEND_URL}/socket.io/`,
        },
        {
          source: '/socket.io/:path*',
          destination: `${BACKEND_URL}/socket.io/:path*`,
        },
      ],
      // Let the explicit /api/ai/harness/message route handler proxy long AI
      // turns without Next's 30-second rewrite timeout. Other API calls still
      // use the standard same-origin proxy when no app route matches.
      afterFiles: [],
      fallback: [
        {
          source: '/api/:path*',
          destination: `${API_URL}/:path*`,
        },
        {
          source: '/lab_records/:path*',
          destination: `${BACKEND_URL}/lab_records/:path*`,
        },
      ],
    };
  },
  async redirects() {
    return [
      { source: '/instructor/content', destination: '/instructor/experiments', permanent: false },
      { source: '/instructor/classes', destination: '/instructor/management', permanent: false },
      { source: '/instructor/catch-up', destination: '/instructor/sessions', permanent: false },
      { source: '/instructor/viva', destination: '/instructor/grading', permanent: false },
      { source: '/instructor/students', destination: '/instructor/analytics?tab=students', permanent: false },
      {
        source: '/free/analytics',
        destination: '/practice/progress',
        permanent: false,
      },
      {
        source: '/free-user/analytics',
        destination: '/practice/progress',
        permanent: false,
      },
      {
        source: '/practice/analytics',
        destination: '/practice/progress',
        permanent: false,
      },
      {
        source: '/practice/daily',
        destination: '/practice/library/daily',
        permanent: false,
      },
      {
        source: '/practice/quest',
        destination: '/practice/library/quest',
        permanent: false,
      },
      {
        source: '/practice/library/study-plans',
        destination: '/practice/library?tab=plans',
        permanent: false,
      },
      {
        source: '/admin/ai-usage',
        destination: '/admin/monitoring',
        permanent: false,
      },
      {
        source: '/practice/courses',
        destination: '/practice',
        permanent: false,
      },
      {
        source: '/practice/certificates',
        destination: '/practice/progress',
        permanent: false,
      },
      {
        source: '/practice/settings',
        destination: '/practice/profile',
        permanent: false,
      },
      {
        source: '/practice/upgrade',
        destination: '/practice/profile',
        permanent: false,
      },
      {
        source: '/practice/announcements',
        destination: '/practice/dashboard',
        permanent: false,
      },
    ];
  },
  images: {
    remotePatterns: [{ protocol: 'http', hostname: 'localhost' }],
  },
};

export default nextConfig;
