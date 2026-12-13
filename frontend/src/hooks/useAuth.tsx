import React, { createContext, useContext, useEffect, useState } from 'react';
import { api, clearTokens, setTokens, User } from '@/services/api';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    const token = localStorage.getItem('claimai_access_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
    } catch {
      clearTokens();
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
    const onExpired = () => {
      clearTokens();
      setUser(null);
    };
    window.addEventListener('claimai:auth-expired', onExpired);
    return () => window.removeEventListener('claimai:auth-expired', onExpired);
  }, []);

  const login = async (email: string, password: string) => {
    const tokens = await api.login({ email, password });
    setTokens(tokens.access_token, tokens.refresh_token);
    const me = await api.me();
    setUser(me);
  };

  const register = async (email: string, password: string, fullName: string) => {
    await api.register({ email, password, full_name: fullName });
    await login(email, password);
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    clearTokens();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
