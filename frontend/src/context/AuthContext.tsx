import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, type ReactNode } from "react";

import { api } from "@/lib/api";
import type { User } from "@/types";

interface RegisterInput {
  email: string;
  password: string;
  first_name?: string;
  last_name?: string;
}

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (data: RegisterInput) => Promise<User>;
  logout: () => Promise<void>;
  updateProfile: (data: { first_name?: string; last_name?: string }) => Promise<User>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    retry: false,
    staleTime: 5 * 60_000,
  });

  const login = async (email: string, password: string) => {
    const user = await api.login({ email, password });
    queryClient.setQueryData(["me"], user);
    return user;
  };

  const register = async (data: RegisterInput) => {
    const user = await api.register(data);
    queryClient.setQueryData(["me"], user);
    return user;
  };

  const logout = async () => {
    await api.logout();
    queryClient.clear();
  };

  const updateProfile = async (data: { first_name?: string; last_name?: string }) => {
    const user = await api.updateProfile(data);
    queryClient.setQueryData(["me"], user);
    return user;
  };

  return (
    <AuthContext.Provider
      value={{
        user: meQuery.data ?? null,
        isLoading: meQuery.isLoading,
        login,
        register,
        logout,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
