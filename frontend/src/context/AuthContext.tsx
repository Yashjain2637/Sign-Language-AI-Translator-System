import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, type User } from "../lib/api";

type AuthContextValue = {
  user: User | null;
  loading: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    displayName: string,
    passwordConfirmation: string,
  ) => Promise<void>;
  logout: () => Promise<void>;
  clearAuth: () => void;
  refresh: () => Promise<void>;
};
const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const refresh = async () => {
    try {
      setUser(await api<User>("/auth/me"));
      setError(null);
    } catch (err) {
      if ((err as { status?: number }).status === 401) setUser(null);
      else setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    void refresh();
  }, []);
  const login = async (email: string, password: string) => {
    setError(null);
    const result = await api<{ user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(result.user);
  };
  const register = async (
    email: string,
    password: string,
    displayName: string,
    passwordConfirmation: string,
  ) => {
    setError(null);
    const result = await api<{ user: User }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        email,
        password,
        password_confirmation: passwordConfirmation,
        display_name: displayName,
      }),
    });
    setUser(result.user);
  };
  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
    }
  };
  const clearAuth = () => {
    setUser(null);
    setError(null);
  };
  return (
    <AuthContext.Provider
      value={useMemo(
        () => ({
          user,
          loading,
          error,
          login,
          register,
          logout,
          clearAuth,
          refresh,
        }),
        [user, loading, error],
      )}
    >
      {children}
    </AuthContext.Provider>
  );
}
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
