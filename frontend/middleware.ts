import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

export function middleware(_request: NextRequest) {
  const isProd = process.env.NODE_ENV === 'production';
  const isLocalStart = process.env.NEXT_LOCAL_START === '1';

  // Next.js statically prerendered (○) routes cannot receive per-request nonces
  // without forcing dynamic rendering globally; 'strict-dynamic' also ignores 'self'.
  // Therefore, we intentionally omit per-request nonce generation and rely on
  // 'unsafe-inline' + explicit origin allowlists here.
  const scriptSrc = isProd
    ? "script-src 'self' 'unsafe-inline' blob: https://cdn.jsdelivr.net https://meet.jit.si https://checkout.razorpay.com https://js.stripe.com"
    : "script-src 'self' 'unsafe-inline' 'unsafe-eval' blob: https://cdn.jsdelivr.net https://meet.jit.si https://checkout.razorpay.com https://js.stripe.com";

  const imgSrc =
    isProd && !isLocalStart
      ? "img-src 'self' data: blob: https:"
      : "img-src 'self' data: blob: https: http://localhost:5000 http://127.0.0.1:5000";

  const connectSrc =
    isProd && !isLocalStart
      ? "connect-src 'self' https: wss:"
      : "connect-src 'self' http://localhost:5000 http://127.0.0.1:5000 http://127.0.0.2:5000 ws://localhost:5000 ws://127.0.0.1:5000 ws://127.0.0.2:5000 https: wss:";

  const csp = [
    "default-src 'self'",
    scriptSrc,
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' data: https://fonts.gstatic.com",
    imgSrc,
    connectSrc,
    "frame-src 'self' blob: https://meet.jit.si https://www.youtube.com https://www.youtube-nocookie.com https://player.vimeo.com https://api.razorpay.com https://checkout.stripe.com",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'self'",
  ].join('; ');

  const response = NextResponse.next();
  response.headers.set('Content-Security-Policy', csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: '/((?!api|_next/static|_next/image|favicon.ico|socket.io).*)',
      missing: [
        { type: 'header', key: 'next-router-prefetch' },
        { type: 'header', key: 'purpose', value: 'prefetch' },
      ],
    },
  ],
};
