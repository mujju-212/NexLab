import { io, Socket } from 'socket.io-client';
import Cookies from 'js-cookie';

let socketInstance: Socket | null = null;
let currentToken: string | null = null;
let socketUnavailable = false;

const NON_SOCKET_ROUTE_PREFIXES = ['/u/', '/verify/', '/login', '/register', '/practice', '/student'];

function isNonSocketRoute(): boolean {
  if (typeof window === 'undefined') return true;
  const path = window.location.pathname || '';
  return NON_SOCKET_ROUTE_PREFIXES.some((prefix) => path === prefix.replace(/\/$/, '') || path.startsWith(prefix));
}

function isSocketMarkedUnavailable(): boolean {
  if (socketUnavailable) return true;
  try {
    if (typeof window !== 'undefined' && window.sessionStorage?.getItem('nexlab_socket_unavailable') === '1') {
      socketUnavailable = true;
      return true;
    }
  } catch {
    // ignore storage errors
  }
  return false;
}

/**
 * Get or initialize the global authenticated Socket.IO connection.
 * Used for receiving real-time user-level notifications (e.g. session started,
 * announcements, alerts) across all authenticated shells and pages.
 */
export function getGlobalSocket(): Socket | null {
  if (typeof window === 'undefined') return null;
  if (isSocketMarkedUnavailable() || (!process.env.NEXT_PUBLIC_SOCKET_URL && isNonSocketRoute())) return null;

  const token = Cookies.get('access_token');
  if (!token) {
    if (socketInstance) {
      socketInstance.disconnect();
      socketInstance = null;
      currentToken = null;
    }
    return null;
  }

  // Reconnect if user/token changed
  if (socketInstance && currentToken !== token) {
    socketInstance.disconnect();
    socketInstance = null;
  }

  if (!socketInstance) {
    const SOCKET_URL =
      process.env.NEXT_PUBLIC_SOCKET_URL ||
      (typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5000');
    currentToken = token;
    const sock = io(SOCKET_URL, {
      auth: { token },
      transports: ['polling'],
      reconnection: false,
      timeout: 4000,
    });
    sock.on('connect_error', () => {
      // If the backend is running without a Socket.IO transport (e.g. plain WSGI),
      // stop polling cleanly instead of flooding HTTP 400 requests.
      socketUnavailable = true;
      try { window.sessionStorage?.setItem('nexlab_socket_unavailable', '1'); } catch {}
      sock.disconnect();
      if (socketInstance === sock) {
        socketInstance = null;
      }
    });
    socketInstance = sock;
  }

  return socketInstance;
}

export function disconnectGlobalSocket(): void {
  if (socketInstance) {
    socketInstance.disconnect();
    socketInstance = null;
    currentToken = null;
  }
}
