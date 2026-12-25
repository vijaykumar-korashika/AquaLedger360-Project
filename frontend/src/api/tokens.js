const REFRESH_KEY = "aqualedger.refresh";
let accessToken = null; // memory only: never written to storage

export const tokens = {
  getAccess: () => accessToken,
  setAccess: (token) => {
    accessToken = token;
  },
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  setRefresh: (token) =>
    token ? localStorage.setItem(REFRESH_KEY, token) : localStorage.removeItem(REFRESH_KEY),
  clear() {
    accessToken = null;
    localStorage.removeItem(REFRESH_KEY);
  },
};