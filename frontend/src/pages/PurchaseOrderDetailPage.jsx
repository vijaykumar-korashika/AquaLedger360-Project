import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import ConfirmDialog from "../components/ConfirmDialog";
import PurchaseOrderForm from "../components/PurchaseOrderForm";
import ReceiveGoodsForm from "../components/ReceiveGoodsForm";
import ResourceForm from "../components/ResourceForm";
import StatusPill from "../components/StatusPill";
import { useToast } from "../components/Toasts";
import { Badge, Card, ErrorBox, Spinner } from "../components/ui";
import { formatDate, formatDateTime, formatKg, formatMoney, titleCase } from "../lib/format";
import { receivingSummary } from "../lib/receiving";
import { validators } from "../lib/validators";

const REASON = [{ name: "reason", label: "Reason", type: "textarea", full: true, required: true, rules: [validators.required] }];
const btn = "rounded-lg px-4 py-2 text-sm font-medium";

export default function PurchaseOrderDetailPage() {
  const { id } = useParams();
  const { user, can } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [dialog, setDialog] = useState(null);

  const orderQuery = useQuery({
    queryKey: ["purchase-orders", "detail", id],
    queryFn: async () => (await api.get(`/purchase-orders/${id}/`)).data,
  });
  const receiptsQuery = useQuery({
    queryKey: ["goods-receipts", "for-order", id],
    queryFn: async () => (await api.get("/goods-receipts/", { params: { purchase_order: id } })).data.results,
    enabled: can("receipt.view"),
  });

  if (orderQuery.isPending) return <Spinner />;
  if (orderQuery.isError) return <ErrorBox error={orderQuery.error} />;
  const order = orderQuery.data;
  const receipts = receiptsQuery.data;
  const summary = receipts ? receivingSummary(order, receipts) : null;
  const progress = Object.fromEntries((summary ?? []).map((s) => [s.grade, s]));

  const isOwnerOrCreator = order.created_by === user.id || user.role === "owner";
  const canEdit = order.status === "draft" && can("purchase.create") && isOwnerOrCreator;
  const canApprove = order.status === "pending_approval" && can("purchase.approve");
  const canReceive = order.status === "approved" && can("inventory.manage");
  const canCancel = order.status === "draft"
    ? canEdit
    : ["pending_approval", "approved"].includes(order.status) && can("purchase.approve");

  const act = (action, message) => async (body) => {
    await api.post(`/purchase-orders/${id}/${action}/`, body);
    await Promise.all(["purchase-orders", "goods-receipts"].map((key) =>
      queryClient.invalidateQueries({ queryKey: [key] })));
    toast(message);
  };
  const close = () => setDialog(null);

  return (
    <div className="space-y-6">
      <Link to="/purchase-orders" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-sky-700">
        <ArrowLeft size={14} /> Purchase orders
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-semibold">{order.po_number}</h1>
            <StatusPill status={order.status} />
            {order.auto_approved && <Badge tone="sky">Auto-approved</Badge>}
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {order.farmer_name} · {formatDate(order.purchase_date)} · created by {order.created_by_name}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canEdit && <button onClick={() => setDialog("edit")} className={`${btn} border border-slate-300 hover:bg-slate-50`}>Edit</button>}
          {canEdit && <button onClick={() => setDialog("submit")} className={`${btn} bg-sky-600 text-white hover:bg-sky-700`}>Submit</button>}
          {canApprove && <button onClick={() => setDialog("approve")} className={`${btn} bg-emerald-600 text-white hover:bg-emerald-700`}>Approve</button>}
          {canApprove && <button onClick={() => setDialog("reject")} className={`${btn} border border-red-300 text-red-700 hover:bg-red-50`}>Reject</button>}
          {canReceive && <button onClick={() => setDialog("receive")} className={`${btn} bg-sky-600 text-white hover:bg-sky-700`}>Receive goods</button>}
          {canCancel && <button onClick={() => setDialog("cancel")} className={`${btn} border border-slate-300 text-slate-600 hover:bg-slate-50`}>Cancel order</button>}
        </div>
      </div>

      {order.status_reason && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <b>{titleCase(order.status)}:</b> {order.status_reason}
        </div>
      )}

      <Card title="Items" padded={false}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Count</th><th className="px-4 py-3">Ordered</th>
                <th className="px-4 py-3">Rate</th><th className="px-4 py-3 text-right">Amount</th>
                {summary && <th className="px-4 py-3">Received</th>}
                {summary && <th className="px-4 py-3">Outstanding</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {order.items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-medium">{item.grade_count}</td>
                  <td className="px-4 py-3">{formatKg(item.quantity_kg)}</td>
                  <td className="px-4 py-3">{formatMoney(item.rate_per_kg)}</td>
                  <td className="px-4 py-3 text-right">{formatMoney(item.amount)}</td>
                  {summary && <td className="px-4 py-3">{formatKg(progress[item.grade]?.received)}</td>}
                  {summary && <td className="px-4 py-3">{formatKg(progress[item.grade]?.outstanding)}</td>}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-200 font-semibold">
                <td className="px-4 py-3" colSpan={3}>Total</td>
                <td className="px-4 py-3 text-right">{formatMoney(order.total_amount)}</td>
                {summary && <td colSpan={2} />}
              </tr>
            </tfoot>
          </table>
        </div>
      </Card>

      {order.notes && <Card title="Notes"><p className="text-sm text-slate-600">{order.notes}</p></Card>}

      {receipts && receipts.length > 0 && (
        <Card title="Goods receipts" padded={false}>
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-3">GRN</th><th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Warehouse</th><th className="px-4 py-3">Accepted</th>
                <th className="px-4 py-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {receipts.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-medium">{r.grn_number}</td>
                  <td className="px-4 py-3">{formatDate(r.received_date)}</td>
                  <td className="px-4 py-3">{r.warehouse_name}</td>
                  <td className="px-4 py-3">{formatKg(r.items.reduce((sum, i) => sum + Number(i.accepted_kg), 0))}</td>
                  <td className="px-4 py-3"><StatusPill status={r.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Card title="History">
        <ol className="space-y-3 border-l-2 border-slate-100 pl-4">
          {order.history.map((h, i) => (
            <li key={i} className="text-sm">
              <p><b>{titleCase(h.to_status)}</b> <span className="text-slate-500">by {h.changed_by_name}</span></p>
              {h.remark && <p className="text-slate-500">{h.remark}</p>}
              <p className="text-xs text-slate-400">{formatDateTime(h.created_at)}</p>
            </li>
          ))}
        </ol>
      </Card>

      {dialog === "edit" && (
        <PurchaseOrderForm order={order} onClose={close} onSaved={() => { close(); toast("Purchase order saved"); }} />
      )}
      {dialog === "submit" && (
        <ConfirmDialog title="Submit for approval" confirmLabel="Submit"
          message="After submitting, the order can no longer be edited. Orders within the approval limit are approved automatically."
          onConfirm={act("submit", "Order submitted")} onClose={close} />
      )}
      {dialog === "approve" && (
        <ConfirmDialog title="Approve purchase order" confirmLabel="Approve"
          message={`Approve ${order.po_number} for ${formatMoney(order.total_amount)}?`}
          onConfirm={act("approve", "Order approved")} onClose={close} />
      )}
      {dialog === "reject" && (
        <ResourceForm title="Reject purchase order" fields={REASON} submitLabel="Reject"
          onSubmit={(v) => act("reject", "Order rejected")({ reason: v.reason })} onClose={close} />
      )}
      {dialog === "cancel" && (
        <ResourceForm title="Cancel purchase order" fields={REASON} submitLabel="Cancel order"
          onSubmit={(v) => act("cancel", "Order cancelled")({ reason: v.reason })} onClose={close} />
      )}
      {dialog === "receive" && (
        <ReceiveGoodsForm presetOrder={order} onClose={close} onSaved={() => toast("Goods received into stock")} />
      )}
    </div>
  );
}