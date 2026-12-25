import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

// Active shrimp grades, for dropdowns.
export function useGrades() {
  return useQuery({
    queryKey: ["grades", "options"],
    queryFn: async () => (await api.get("/grades/", { params: { is_active: true } })).data.results,
    staleTime: 5 * 60_000,
  });
}