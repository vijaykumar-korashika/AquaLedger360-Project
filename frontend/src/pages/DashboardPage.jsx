import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Card, ErrorBox, Spinner, StatCard } from "../components/ui";
import { NAV_ITEMS, visibleNav } from "../config/navigation";
import { daysAgo, formatINR, formatKg, isoDate } from "../lib/format";

function ManagementDashboard() {
  const summary = useQuery({
    queryKey: ["reports", "summary"],
    queryFn: async () => (await api.get("/reports/summary/")).data,
  });
  const trend = useQuery({
    queryKey: ["reports", "trend"],
    queryFn: async () =>
      (await api.get("/reports/trend/", { params: { from: isoDate(daysAgo(13)), to: isoDate(new Date()) } })).data,
  });

  if (summary.isPending) return <Spinner />;
  if (summary.isError) return <ErrorBox error={summary.error} />;
  const d = summary.data;
  const chartData = (trend.data ?? []).map((row) => ({
    label: `${row.date.slice(8)}/${row.date.slice(5, 7)}`,
    revenue: Number(row.revenue),
    purchases: Number(row.purchases),
    expenses: Number(row.expenses),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Business overview</h1>
        <p className="text-sm text-slate-500">This month, {d.period.from} to {d.period.to}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Revenue" value={formatINR(d.revenue)} hint="Dispatched orders" />
        <StatCard label="Purchases" value={formatINR(d.purchases)} hint="Accepted goods received" />
        <StatCard label="Expenses" value={formatINR(d.expenses)} hint="Approved expenses" />
        <StatCard label="Operating result" value={formatINR(d.operating_result)}
          tone={Number(d.operating_result) >= 0 ? "good" : "bad"} hint="Not accounting profit" />
        <StatCard label="Collections" value={formatINR(d.collections)} />
        <StatCard label="Receivables" value={formatINR(d.receivables)} hint="Owed by customers"
          tone={d.customers_over_limit > 0 ? "warn" : "default"} />
        <StatCard label="Payables" value={formatINR(d.payables)} hint="Owed to farmers" />
        <StatCard label="Over credit limit" value={d.customers_over_limit}
          tone={d.customers_over_limit > 0 ? "bad" : "good"} hint="Customers" />
      </div>

      <Card title="Last 14 days">
        <div className="h-72">
          {trend.isError ? <ErrorBox error={trend.error} /> : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" />
                <YAxis width={56} tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)}k` : v)} />
                <Tooltip formatter={(v) => formatINR(v)} />
                <Legend />
                <Bar dataKey="revenue" name="Revenue" fill="#0ea5e9" />
                <Bar dataKey="purchases" name="Purchases" fill="#f59e0b" />
                <Bar dataKey="expenses" name="Expenses" fill="#ef4444" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Stock on hand">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-400">
              <tr><th className="pb-2">Count</th><th>On hand</th><th>Reserved</th><th>Available</th></tr>
            </thead>
            <tbody>
              {d.stock.map((row) => (
                <tr key={row.grade_count} className="border-t border-slate-100">
                  <td className="py-2 font-medium">{row.grade_count}</td>
                  <td>{formatKg(row.quantity_kg)}</td>
                  <td>{formatKg(row.reserved_kg)}</td>
                  <td>{formatKg(row.available_kg)}</td>
                </tr>
              ))}
              {d.stock.length === 0 && <tr><td colSpan={4} className="py-4 text-center text-slate-400">No stock yet</td></tr>}
            </tbody>
          </table>
        </Card>
        <Card title="Top customers this month">
          <ul className="divide-y divide-slate-100 text-sm">
            {d.top_customers.map((c) => (
              <li key={c.code} className="flex justify-between py-2">
                <span>{c.name}</span><span className="font-medium">{formatINR(c.total)}</span>
              </li>
            ))}
            {d.top_customers.length === 0 && <li className="py-4 text-center text-slate-400">No sales yet</li>}
          </ul>
        </Card>
      </div>
    </div>
  );
}

function WelcomeDashboard() {
  const { user, canAny } = useAuth();
  const shortcuts = visibleNav(NAV_ITEMS, canAny).filter((i) => i.path !== "/");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Welcome, {user.full_name}</h1>
        <p className="text-sm text-slate-500">Choose where to work</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shortcuts.map(({ path, label, icon: Icon }) => (
          <Link key={path} to={path}
            className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm hover:border-sky-300">
            <Icon size={22} className="text-sky-600" />
            <span className="font-medium">{label}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const { can } = useAuth();
  return can("report.view") ? <ManagementDashboard /> : <WelcomeDashboard />;
}