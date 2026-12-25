import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import DataTable from "../components/DataTable";
import PurchaseOrderForm from "../components/PurchaseOrderForm";
import StatusPill from "../components/StatusPill";
import { useToast } from "../components/Toasts";
import { Card } from "../components/ui";
import { usePagedList } from "../hooks/usePagedList";
import { formatDate, formatMoney } from "../lib/format";

const STATUSES = ["draft", "pending_approval", "approved", "rejected", "cancelled"];

export default function PurchaseOrdersPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const list = usePagedList("purchase-orders", { initialFilters: { status: "" }, ordering: "-created_at" });

  const columns = [
    { header: "PO number", render: (r) => (
      <Link to={`/purchase-orders/${r.id}`} className="font-medium text-sky-700 hover:underline">{r.po_number}</Link>) },
    { header: "Farmer", render: (r) => r.farmer_name },
    { header: "Date", render: (r) => formatDate(r.purchase_date) },
    { header: "Total", className: "text-right", render: (r) => formatMoney(r.total_amount) },
    { header: "Status", render: (r) => <StatusPill status={r.status} /> },
    { header: "Created by", render: (r) => r.created_by_name },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Purchase orders</h1>
          <p className="text-sm text-slate-500">Shrimp bought from farmers</p>
        </div>
        {can("purchase.create") && (
          <button onClick={() => setCreating(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700">
            <Plus size={16} /> New purchase order
          </button>
        )}
      </div>
      <Card padded={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <div className="relative min-w-60 flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input value={list.search} onChange={(e) => list.setSearch(e.target.value)}
              placeholder="Search PO number or farmer"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-sky-500 focus:ring-4 focus:ring-sky-100" />
          </div>
          <select value={list.filters.status} onChange={(e) => list.setFilter("status", e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-sky-500">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
          </select>
        </div>
        <DataTable columns={columns} query={list.query} page={list.page} onPage={list.setPage}
          empty="No purchase orders yet." />
      </Card>
      {creating && (
        <PurchaseOrderForm onClose={() => setCreating(false)}
          onSaved={(order) => { toast("Purchase order created"); navigate(`/purchase-orders/${order.id}`); }} />
      )}
    </div>
  );
}