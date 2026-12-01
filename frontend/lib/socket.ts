import { io, Socket } from 'socket.io-client';
import Cookies from 'js-cookie';
import { useAuthStore } from '@/store/auth-store';

let socketInstance: Socket | null = null;
let currentAuthKey: string | null = null;

const NON_SOCKET_ROUTE_PREFIXES = ['/u/', '/verify/', '/login', '/register', '/practice', '/student'];

function isNonSocketRoute(): boolean {
  if (typeof window === 'undefined') return true;
  const path = window.location.pathname || '';
  return NON_SOCKET_ROUTE_PREFIXES.some((prefix) => path === prefix.replace(/\/$/, '') || path.startsWith(prefix));
}

/**
 * Get or initialize the global authenticated Socket.IO connection.
 * Used for receiving real-time user-level notifications (e.g. session started,
 * announcements, alerts) across all authenticated shells and pages.
 */
export function getGlobalSocket(): Socket | null {
  if (typeof window === 'undefined') return null;
  if (!process.env.NEXT_PUBLIC_SOCKET_URL && isNonSocketRoute()) return null;

  const token = Cookies.get('access_token');
  const csrfToken = Cookies.get('csrf_access_token');
  const isAuthenticated = useAuthStore.getState().isAuthenticated;

  if (!token && !csrfToken && !isAuthenticated) {
    if (socketInstance) {
      socketInstance.disconnect();
      socketInstance = null;
      currentAuthKey = null;
    }
    return null;
  }

  const authKey = token || csrfToken || 'cookie-session';

  // Reconnect if user/token changed
  if (socketInstance && currentAuthKey !== authKey) {
    socketInstance.disconnect();
    socketInstance = null;
  }

  if (!socketInstance) {
    const SOCKET_URL =
      process.env.NEXT_PUBLIC_SOCKET_URL ||
      (typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5000');
    currentAuthKey = authKey;
    const sock = io(SOCKET_URL, {
      ...(token ? { auth: { token } } : {}),
      withCredentials: true,
      transports: ['polling'],
      reconnection: true,
      reconnectionAttempts: 5,
      reconnectionDelay: 2000,
      timeout: 4000,
    });
    socketInstance = sock;
  }

  return socketInstance;
}

export function disconnectGlobalSocket(): void {
  if (socketInstance) {
    socketInstance.disconnect();
    socketInstance = null;
    currentAuthKey = null;
  }
}
