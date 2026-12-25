import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, refreshAccessToken, setAuthFailureHandler } from "../api/client";
import { tokens } from "../api/tokens";
import { makeChecker } from "./permissions";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = useCallback(async () => {
    const { data } = await api.get("/auth/me/");
    setUser(data);
    return data;
  }, []);

  // On page load: if a refresh token exists, restore the session.
  useEffect(() => {
    setAuthFailureHandler(() => {
      queryClient.clear();
      setUser(null);
    });
    let cancelled = false;
    (async () => {
      if (!tokens.getRefresh()) {
        setLoading(false);
        return;
      }
      try {
        await refreshAccessToken();
        const { data } = await api.get("/auth/me/");
        if (!cancelled) setUser(data);
      } catch {
        tokens.clear();
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [queryClient]);

  const login = useCallback(async (email, password) => {
    const { data } = await api.post("/auth/login/", { email, password });
    tokens.setAccess(data.access);
    tokens.setRefresh(data.refresh);
    try {
      return await loadProfile();
    } catch (error) {
      tokens.clear();
      throw error;
    }
  }, [loadProfile]);

  const changePassword = useCallback(async (currentPassword, newPassword) => {
    const { data } = await api.post("/auth/change-password/", {
      current_password: currentPassword,
      new_password: newPassword,
    });
    tokens.setAccess(data.access); // the server ended every older sign-in and issued these
    tokens.setRefresh(data.refresh);
    return loadProfile();
  }, [loadProfile]);

  const logout = useCallback(async () => {
    const refresh = tokens.getRefresh();
    try {
      if (refresh) await api.post("/auth/logout/", { refresh });
    } catch {
      /* signing out locally still works */
    }
    tokens.clear();
    queryClient.clear();
    setUser(null);
  }, [queryClient]);

  const checker = useMemo(() => makeChecker(user?.permissions ?? []), [user]);
  const value = useMemo(
    () => ({ user, loading, login, logout, changePassword, ...checker }),
    [user, loading, login, logout, changePassword, checker],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);