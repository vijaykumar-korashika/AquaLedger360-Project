
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { LogOut, Menu, X } from "lucide-react";

import { useAuth } from "../auth/AuthContext";
import { NAV_ITEMS, visibleNav } from "../config/navigation";
import { roleLabel } from "../lib/roles";
import { useRealtime } from "../realtime/useRealtime";

import NotificationBell from "./NotificationBell";

function Sidebar({ items, onNavigate }) {
  const groups = [...new Set(items.map((i) => i.group))];

  return (
    <nav className="space-y-5 px-3 py-4">
      {groups.map((group) => (
        <div key={group}>
          <p className="mb-1 px-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            {group}
          </p>

          {items
            .filter((i) => i.group === group)
            .map(({ path, label, icon: Icon }) => (
              <NavLink
                key={path}
                to={path}
                end={path === "/"}
                onClick={onNavigate}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${
                    isActive
                      ? "bg-sky-50 font-medium text-sky-700"
                      : "text-slate-600 hover:bg-slate-100"
                  }`
                }
              >
                <Icon size={18} />
                {label}
              </NavLink>
            ))}
        </div>
      ))}
    </nav>
  );
}

export default function Layout() {
  const { user, logout, canAny } = useAuth();

  const [open, setOpen] = useState(false);

  useRealtime();

  const items = visibleNav(NAV_ITEMS, canAny);

  return (
    <div className="min-h-screen lg:flex">

      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:block">
        <div className="px-6 py-5 text-lg font-bold text-sky-700">
          AquaLedger360
        </div>

        <Sidebar items={items} />
      </aside>

      {/* Mobile Sidebar */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">

          <div
            className="absolute inset-0 bg-black/40"
            onClick={() => setOpen(false)}
          />

          <aside className="absolute left-0 top-0 h-full w-64 overflow-y-auto bg-white shadow-xl">
            <div className="flex items-center justify-between px-6 py-5">
              <span className="text-lg font-bold text-sky-700">
                AquaLedger360
              </span>

              <button
                onClick={() => setOpen(false)}
                aria-label="Close menu"
              >
                <X size={20} />
              </button>
            </div>

            <Sidebar
              items={items}
              onNavigate={() => setOpen(false)}
            />
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">

        {/* Header */}
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">

          {/* Mobile Menu Button */}
          <button
            className="rounded p-2 hover:bg-slate-100 lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={20} />
          </button>

          {/* Header Right Section */}
          <div className="ml-auto flex items-center gap-3">

            {/* Notifications */}
            <NotificationBell />

            {/* Account Profile Link */}
            <Link
              to="/account"
              className="text-right leading-tight transition-opacity hover:opacity-80"
            >
              <p className="text-sm font-medium text-slate-800">
                {user?.full_name || "User"}
              </p>

              <p className="text-xs text-slate-500">
                {roleLabel(user?.role)}
              </p>
            </Link>

            {/* Logout */}
            <button
              onClick={logout}
              className="rounded-full p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Sign out"
            >
              <LogOut size={18} />
            </button>

          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 p-4 lg:p-6">
          <Outlet />
        </main>

      </div>
    </div>
  );
}
