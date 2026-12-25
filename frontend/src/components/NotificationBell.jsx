import { useState } from "react";
import { Link } from "react-router-dom";
import { Bell } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export default function NotificationBell() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });

  const { data: unread = 0 } = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: async () => (await api.get("/notifications/unread-count/")).data.unread,
    refetchInterval: 60_000,
  });
  const { data: items = [] } = useQuery({
    queryKey: ["notifications", "unread-list"],
    queryFn: async () => (await api.get("/notifications/", { params: { is_read: false } })).data.results,
    enabled: open,
  });
  const markRead = useMutation({
    mutationFn: (id) => api.post(`/notifications/${id}/read/`),
    onSuccess: refresh,
  });
  const markAll = useMutation({
    mutationFn: () => api.post("/notifications/read-all/"),
    onSuccess: refresh,
  });

  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-full p-2 text-slate-600 hover:bg-slate-100"
        aria-label="Notifications"
      >
        <Bell size={20} />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-xs font-semibold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            <button onClick={() => markAll.mutate()} className="text-xs text-sky-600 hover:underline">
              Mark all read
            </button>
          </div>
          <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
            {items.length === 0 && <li className="px-4 py-6 text-center text-sm text-slate-400">All caught up</li>}
            {items.map((n) => (
              <li key={n.id}>
                <button onClick={() => markRead.mutate(n.id)} className="block w-full px-4 py-3 text-left hover:bg-slate-50">
                  <p className="text-sm font-medium text-slate-800">{n.title}</p>
                  <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{n.message}</p>
                </button>
              </li>
            ))}
          </ul>
          <Link to="/notifications" onClick={() => setOpen(false)}
            className="block border-t border-slate-100 px-4 py-2 text-center text-xs text-sky-600 hover:underline">
            See all
          </Link>
        </div>
      )}
    </div>
  );
}