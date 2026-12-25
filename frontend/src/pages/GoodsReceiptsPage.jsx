import { useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { PackagePlus, Search } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import DataTable from "../components/DataTable";
import Modal from "../components/Modal";
import ReceiveGoodsForm from "../components/ReceiveGoodsForm";
import ResourceForm from "../components/ResourceForm";
import StatusPill from "../components/StatusPill";
import { useToast } from "../components/Toasts";
import { Card } from "../components/ui";
import { usePagedList } from "../hooks/usePagedList";
import { formatDate, formatDateTime, formatKg } from "../lib/format";
import { validators } from "../lib/validators";

const REASON = [{ name: "reason", label: "Reason", type: "textarea", full: true, required: true, rules: [validators.required] }];
const sum = (receipt, field) => receipt.items.reduce((total, item) => total + Number(item[field]), 0);

function ReceiptDetail({ receipt, onClose }) {
  return (
    <Modal title={`${receipt.grn_number} · ${receipt.po_number}`} onClose={onClose} size="lg">
      <div className="space-y-4 text-sm">
        <p className="text-slate-500">
          {receipt.warehouse_name} · {formatDate(receipt.received_date)} · received by {receipt.received_by_name}
          {receipt.batch_no && ` · batch ${receipt.batch_no}`}
        </p>
        <table className="w-full">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="pb-2">Count</th><th>Received</th><th>Rejected</th><th>Accepted into stock</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {receipt.items.map((i) => (
              <tr key={i.id}>
                <td className="py-2 font-medium">{i.grade_count}</td>
                <td>{formatKg(i.received_kg)}</td><td>{formatKg(i.rejected_kg)}</td><td>{formatKg(i.accepted_kg)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {receipt.notes && <p className="text-slate-600">{receipt.notes}</p>}
        {receipt.status === "cancelled" && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-800">
            Cancelled {formatDateTime(receipt.cancelled_at)}: {receipt.cancel_reason}
          </div>
        )}
      </div>
    </Modal>
  );
}

export default function GoodsReceiptsPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [receiving, setReceiving] = useState(false);
  const [viewing, setViewing] = useState(null);
  const [cancelling, setCancelling] = useState(null);
  const list = usePagedList("goods-receipts", { initialFilters: { status: "" }, ordering: "-created_at" });
  const canManage = can("inventory.manage");

  const cancel = async ({ reason }) => {
    await api.post(`/goods-receipts/${cancelling.id}/cancel/`, { reason });
    await Promise.all(["goods-receipts", "purchase-orders", "stock"].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] })));
    toast("Receipt cancelled and stock reversed");
  };

  const columns = [
    { header: "GRN", render: (r) => <span className="font-medium">{r.grn_number}</span> },
    { header: "Purchase order", render: (r) =>
      can("purchase.view") ? (
        <Link to={`/purchase-orders/${r.purchase_order}`} className="text-sky-700 hover:underline">{r.po_number}</Link>
      ) : r.po_number },
    { header: "Warehouse", render: (r) => r.warehouse_name },
    { header: "Date", render: (r) => formatDate(r.received_date) },
    { header: "Accepted", render: (r) => formatKg(sum(r, "accepted_kg")) },
    { header: "Rejected", render: (r) => formatKg(sum(r, "rejected_kg")) },
    { header: "Status", render: (r) => <StatusPill status={r.status} /> },
    { header: "", className: "text-right whitespace-nowrap", render: (r) => (
      <div className="flex justify-end gap-4 text-sm">
        <button className="text-sky-600 hover:underline" onClick={() => setViewing(r)}>View</button>
        {canManage && r.status === "posted" && (
          <button className="text-red-600 hover:underline" onClick={() => setCancelling(r)}>Cancel</button>
        )}
      </div>) },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Goods receipts</h1>
          <p className="text-sm text-slate-500">Shrimp received into warehouses</p>
        </div>
        {canManage && (
          <button onClick={() => setReceiving(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700">
            <PackagePlus size={16} /> Receive goods
          </button>
        )}
      </div>
      <Card padded={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <div className="relative min-w-60 flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input value={list.search} onChange={(e) => list.setSearch(e.target.value)}
              placeholder="Search GRN, PO number or batch"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-sky-500 focus:ring-4 focus:ring-sky-100" />
          </div>
          <select value={list.filters.status} onChange={(e) => list.setFilter("status", e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-sky-500">
            <option value="">All statuses</option>
            <option value="posted">Posted</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
        <DataTable columns={columns} query={list.query} page={list.page} onPage={list.setPage}
          empty="No goods receipts yet." />
      </Card>

      {receiving && <ReceiveGoodsForm onClose={() => setReceiving(false)} onSaved={() => toast("Goods received into stock")} />}
      {viewing && <ReceiptDetail receipt={viewing} onClose={() => setViewing(null)} />}
      {cancelling && (
        <ResourceForm title={`Cancel ${cancelling.grn_number}`} fields={REASON} submitLabel="Cancel receipt"
          onSubmit={cancel} onClose={() => setCancelling(null)} />
      )}
    </div>
  );
}