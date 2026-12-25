import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { Card, ErrorBox, Spinner } from "../components/ui";
import { titleCase } from "../lib/format";

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const { data, isPending, isError, error } = useQuery({
    queryKey: ["notifications", "page", unreadOnly],
    queryFn: async () =>
      (await api.get("/notifications/", { params: unreadOnly ? { is_read: false } : {} })).data,
  });
  const markRead = useMutation({
    mutationFn: (id) => api.post(`/notifications/${id}/read/`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Notifications</h1>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
          Unread only
        </label>
      </div>
      {isPending && <Spinner />}
      {isError && <ErrorBox error={error} />}
      {data && (
        <Card>
          <ul className="divide-y divide-slate-100">
            {data.results.map((n) => (
              <li key={n.id} className={`flex items-start justify-between gap-4 py-3 ${n.is_read ? "opacity-60" : ""}`}>
                <div>
                  <p className="text-sm font-medium">{n.title}
                    <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">{titleCase(n.category)}</span>
                  </p>
                  <p className="mt-0.5 text-sm text-slate-600">{n.message}</p>
                  <p className="mt-1 text-xs text-slate-400">{new Date(n.created_at).toLocaleString("en-IN")}</p>
                </div>
                {!n.is_read && (
                  <button onClick={() => markRead.mutate(n.id)} className="shrink-0 text-xs text-sky-600 hover:underline">
                    Mark read
                  </button>
                )}
              </li>
            ))}
            {data.results.length === 0 && <li className="py-8 text-center text-sm text-slate-400">Nothing here</li>}
          </ul>
        </Card>
      )}
    </div>
  );
}
