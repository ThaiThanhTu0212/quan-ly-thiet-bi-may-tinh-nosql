'use client';

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { ApiError, authRequest, type User } from '@/lib/api';

interface Session {
  user: User | null;
  pending: boolean;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [pending, setPending] = useState(true);

  useEffect(() => {
    let active = true;
    authRequest<User>('me')
      .then(current => { if (active) setUser(current); })
      .catch(() => {})
      .finally(() => { if (active) setPending(false); });
    return () => { active = false; };
  }, []);

  async function login(username: string, password: string) {
    await authRequest<{ user: User }>('login?cookie_only=true', { username, password });
    let current: User;
    try {
      current = await authRequest<User>('me');
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        throw new Error('Không lưu được phiên đăng nhập. Kiểm tra cookie của website và dùng cùng một địa chỉ khi mở web.');
      }
      throw error;
    }
    setUser(current);
    return current;
  }

  async function logout() {
    await authRequest<void>('logout', {});
    setUser(null);
  }

  async function refresh() { setUser(await authRequest<User>('me')); }

  return <SessionContext.Provider value={{ user, pending, login, logout, refresh }}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const session = useContext(SessionContext);
  if (!session) throw new Error('Phiên đăng nhập chưa được khởi tạo.');
  return session;
}
