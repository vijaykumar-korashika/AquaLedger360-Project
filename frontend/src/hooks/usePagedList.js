
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { PAGE_SIZE } from "../components/DataTable";


export function usePagedList(resource, {
  initialFilters = {},
  ordering = "",
} = {}) {
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState(initialFilters);
  const [page, setPage] = useState(1);

  const setFilter = (name, value) => {
    setFilters((previous) => ({
      ...previous,
      [name]: value,
    }));

    setPage(1);
  };

  const updateSearch = (value) => {
    setSearch(value);
    setPage(1);
  };

  const query = useQuery({
    queryKey: [
      resource,
      "list",
      { search, filters, page, ordering },
    ],

    queryFn: async () => {
      const params = {
        page,
        page_size: PAGE_SIZE,
        ...Object.fromEntries(
          Object.entries(filters).filter(
            ([, value]) => value !== ""
          )
        ),
      };

      if (search.trim()) {
        params.search = search.trim();
      }

      if (ordering) {
        params.ordering = ordering;
      }

      const response = await api.get(`/${resource}/`, {
        params,
      });

      return response.data;
    },

    placeholderData: (previousData) => previousData,
    staleTime: 30_000,
  });

  return {
    search,
    setSearch: updateSearch,
    filters,
    setFilter,
    page,
    setPage,
    query,
  };
}
export function useDebounced(value, delay = 300) {
  const [debouncedValue, setDebouncedValue] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedValue(value);
    }, delay);

    return () => clearTimeout(timer);
  }, [value, delay]);

  return debouncedValue;
}