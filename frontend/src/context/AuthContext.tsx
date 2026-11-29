import { createContext, useContext, useState, ReactNode, useEffect, useCallback } from 'react';
import { authService, LoginPayload, RegisterPayload } from '../services/auth.service';
import { User, UserRole } from '../types';

interface AuthContextProps {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  sessionExpired: boolean;
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  enterPreviewMode: (role?: UserRole) => void;
  logout: () => void;
  clearSessionExpired: () => void;
  hasRole: (roles: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthContextProps | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(() => {
    const stored = localStorage.getItem('user');
    if (!stored) return null;
    try {
      return JSON.parse(stored) as User;
    } catch {
      return null;
    }
  });

  const [token, setToken] = useState<string | null>(() => localStorage.getItem('token'));
  const [sessionExpired, setSessionExpired] = useState(false);

  const logout = useCallback(() => {
    setUser(null);
    setToken(null);
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      logout();
      setSessionExpired(true);
    };
    window.addEventListener('auth:expired', handleExpired);
    return () => window.removeEventListener('auth:expired', handleExpired);
  }, [logout]);

  const login = async (payload: LoginPayload) => {
    const data = await authService.login(payload);
    setToken(data.access_token);
    setUser(data.user);
    setSessionExpired(false);
    localStorage.setItem('token', data.access_token);
    localStorage.setItem('user', JSON.stringify(data.user));
  };

  const register = async (payload: RegisterPayload) => {
    const data = await authService.register(payload);
    if (data.access_token && data.user) {
      setToken(data.access_token);
      setUser(data.user);
      setSessionExpired(false);
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));
    }
  };

  const hasRole = useCallback(
    (roles: UserRole[]) => {
      if (!user) return false;
      return roles.includes(user.role);
    },
    [user]
  );

  const clearSessionExpired = useCallback(() => setSessionExpired(false), []);

  const enterPreviewMode = useCallback((role: UserRole = 'ADMIN') => {
    const previewUser: User = {
      id: 'preview-user',
      name: `UI Preview (${role})`,
      email: 'preview@local',
      role,
    };
    setUser(previewUser);
    setToken('dev-preview-token');
    setSessionExpired(false);
    localStorage.setItem('user', JSON.stringify(previewUser));
    localStorage.setItem('token', 'dev-preview-token');
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(token && user),
        sessionExpired,
        login,
        register,
        enterPreviewMode,
        logout,
        clearSessionExpired,
        hasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextProps => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
};
