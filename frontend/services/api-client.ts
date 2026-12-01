import axios from 'axios';
import Cookies from 'js-cookie';
import { disconnectGlobalSocket } from '@/lib/socket';
import { queryClient } from '@/lib/query-client';

const AUTH_EXPIRY_CODES = new Set([
  'token_expired',
  'invalid_token',
  'revoked_token',
  'fresh_token_required',
]);

let isRedirecting = false;

// Default to same-origin '/api' so Next.js rewrites keep cookies & csrf_access_token same-origin.
export const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || '/api',
  timeout: 60000, // allow deep analytics and multi-step AI agent operations
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor — rely on HttpOnly nexlab_access cookie + CSRF token header
apiClient.interceptors.request.use((config) => {
  const method = (config.method || 'get').toUpperCase();
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = Cookies.get('csrf_access_token');
    if (csrf) {
      config.headers['X-CSRF-TOKEN'] = csrf;
    }
  }
  // Legacy Bearer fallback only if an explicit non-HttpOnly cookie is present (e.g. impersonation)
  const legacyToken = Cookies.get('access_token');
  if (legacyToken && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${legacyToken}`;
  }
  return config;
});

// Response interceptor — handle 401 / expired token (JWT expired or revoked)
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error.response?.status;
    const errData = error.response?.data;
    const errCode = typeof errData?.code === 'string' ? errData.code : '';
    const errText = typeof errData?.error === 'string' ? errData.error : '';
    const is422AuthExpiry =
      status === 422 &&
      (AUTH_EXPIRY_CODES.has(errCode) ||
        errText.includes('token_expired') ||
        errText.includes('invalid_token') ||
        errText.includes('revoked_token') ||
        errText.includes('fresh_token_required'));
    const isAuthError = status === 401 || is422AuthExpiry;
    if (isAuthError) {
      Cookies.remove('access_token', { path: '/' });
      Cookies.remove('csrf_access_token', { path: '/' });
      if (typeof window !== 'undefined') {
        localStorage.removeItem('access_token');
        disconnectGlobalSocket();
        queryClient.clear();
        import('@/store/auth-store')
          .then((m) => m.useAuthStore.getState().clearAuth())
          .catch(() => {});
        if (
          !isRedirecting &&
          !window.location.pathname.startsWith('/login') &&
          !window.location.pathname.startsWith('/register')
        ) {
          isRedirecting = true;
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(error);
  }
);
