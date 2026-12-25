import axios from "axios";
import { tokens } from "./tokens";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000/api/v1";
export const api = axios.create({ baseURL: API_URL });

let refreshing = null; // one shared refresh call, however many requests are waiting
let onAuthFailure = () => {};
export const setAuthFailureHandler = (handler) => {
  onAuthFailure = handler;
};

export function refreshAccessToken() {
  const refresh = tokens.getRefresh();
  if (!refresh) return Promise.reject(new Error("No refresh token"));
  if (!refreshing) {
    refreshing = axios
      .post(`${API_URL}/auth/refresh/`, { refresh })
      .then(({ data }) => {
        tokens.setAccess(data.access);
        if (data.refresh) tokens.setRefresh(data.refresh); // rotated token
        return data.access;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

api.interceptors.request.use((config) => {
  const token = tokens.getAccess();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const isAuthCall = /\/auth\/(login|refresh)\//.test(original?.url ?? "");
    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      try {
        const token = await refreshAccessToken();
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      } catch {
        tokens.clear();
        onAuthFailure();
      }
    }
    return Promise.reject(error);
  },
);




