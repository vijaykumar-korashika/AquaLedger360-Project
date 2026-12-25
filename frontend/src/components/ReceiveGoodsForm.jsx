import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { fieldErrorsFrom, itemErrorsFrom } from "../lib/forms";
import { formatKg, isoDate } from "../lib/format";
import { receivingSummary, toReceiptItems, validateReceiptRows } from "../lib/receiving";
import ItemRows from "./ItemRows";
import LookupField from "./LookupField";
import Modal from "./Modal";

const input = "w-full rounded-lg border bg-white px-3 py-2 text-sm outline-none focus:ring-4";
const ok = "border-slate-300 focus:border-sky-500 focus:ring-sky-100";
const bad = "border-red-400 focus:border-red-500 focus:ring-red-100";
const text = (value) => <span className="block py-1.5">{value}</span>;

export default function ReceiveGoodsForm({ presetOrder = null, onClose, onSaved }) {
  const queryClient = useQueryClient();
  const today = isoDate(new Date());
  const [order, setOrder] = useState(presetOrder);
  const [warehouse, setWarehouse] = useState("");
  const [date, setDate] = useState(today);
  const [batchNo, setBatchNo] = useState("");
  const [notes, setNotes] = useState("");
  const [rows, setRows] = useState([]);
  const [rowsFor, setRowsFor] = useState(null);
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const warehouses = useQuery({
    queryKey: ["warehouses", "options"],
    queryFn: async () => (await api.get("/warehouses/", { params: { is_active: true } })).data.results,
  });
  const receipts = useQuery({
    queryKey: ["goods-receipts", "for-order", order?.id],
    queryFn: async () => (await api.get("/goods-receipts/", { params: { purchase_order: order.id } })).data.results,
    enabled: Boolean(order),
  });

  // Pre-fill each line with what is still outstanding, once per chosen order.
  useEffect(() => {
    if (order && receipts.data && rowsFor !== order.id) {
      setRows(receivingSummary(order, receipts.data).map((s) => ({
        ...s,
        received_kg: s.outstanding > 0 ? String(s.outstanding) : "",
        rejected_kg: "",
      })));
      setRowsFor(order.id);
    }
  }, [order, receipts.data, rowsFor]);

  const choose = (selected) => {
    setOrder(selected);
    setRows([]);
    setRowsFor(null);
  };
  const warehouseChoices = warehouses.data ?? [];
  const warehouseId = warehouse || (warehouseChoices.length === 1 ? warehouseChoices[0].id : "");

  const columns = [
    { name: "grade_count", label: "Count", render: (r) => <span className="block py-1.5 font-medium">{r.grade_count}</span> },
    { name: "ordered", label: "Ordered", render: (r) => text(formatKg(r.ordered)) },
    { name: "received", label: "Received so far", render: (r) => text(formatKg(r.received)) },
    { name: "outstanding", label: "Outstanding", render: (r) => text(formatKg(r.outstanding)) },
    { name: "received_kg", label: "Receive now (kg)" },
    { name: "rejected_kg", label: "Of which rejected (kg)" },
  ];

  const submit = async (event) => {
    event.preventDefault();
    const problems = {};
    if (!order) problems.order = "Choose a purchase order.";
    if (!warehouseId) problems.warehouse = "Choose a warehouse.";
    if (!date) problems.received_date = "Choose the received date.";
    else if (date > today) problems.received_date = "Cannot be in the future.";
    const { errors: rowProblems, anything } = validateReceiptRows(rows);
    if (order && !anything && Object.keys(rowProblems).length === 0) {
      problems.general = "Enter a received quantity for at least one count.";
    }
    if (Object.keys(problems).length || Object.keys(rowProblems).length) {
      setErrors({ ...problems, rows: rowProblems });
      return;
    }
    // Lines with nothing received are not sent, so remember where each sent line came from.
    const included = rows.flatMap((row, i) => (Number(row.received_kg) > 0 ? [i] : []));
    setBusy(true);
    setErrors({});
    try {
      await api.post("/goods-receipts/", {
        purchase_order: order.id, warehouse: warehouseId, received_date: date,
        batch_no: batchNo, notes, items: toReceiptItems(rows),
      });
      await Promise.all(["goods-receipts", "purchase-orders", "stock"].map((key) =>
        queryClient.invalidateQueries({ queryKey: [key] })));
      onSaved();
      onClose();
    } catch (error) {
      const { errors: fieldErrors, general } = fieldErrorsFrom(error);
      const { rows: serverRows, messages } = itemErrorsFrom(error);
      delete fieldErrors.items;
      const mapped = Object.fromEntries(
        Object.entries(serverRows).map(([k, v]) => [included[Number(k)], v]));
      setErrors({ ...fieldErrors, rows: mapped, general: [general, ...messages].filter(Boolean).join(" | ") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Receive goods" size="xl" onClose={onClose}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {errors.general && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {errors.general}
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <p className="mb-1 text-sm font-medium text-slate-700">Purchase order <span className="text-red-500">*</span></p>
            <LookupField endpoint="purchase-orders" params={{ status: "approved" }} value={order}
              onChange={choose} disabled={Boolean(presetOrder)} error={errors.order}
              labelOf={(o) => `${o.po_number} · ${o.farmer_name}`}
              placeholder="Search approved orders by number or farmer" />
            {errors.order && <p className="mt-1 text-xs text-red-600">{errors.order}</p>}
          </div>
          <label className="block text-sm font-medium text-slate-700">
            Warehouse <span className="text-red-500">*</span>
            <select value={warehouseId} onChange={(e) => setWarehouse(e.target.value)}
              className={`mt-1 ${input} ${errors.warehouse ? bad : ok}`}>
              <option value="">Select...</option>
              {warehouseChoices.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
            {errors.warehouse && <p className="mt-1 text-xs font-normal text-red-600">{errors.warehouse}</p>}
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Received date <span className="text-red-500">*</span>
            <input type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)}
              className={`mt-1 ${input} ${errors.received_date ? bad : ok}`} />
            {errors.received_date && <p className="mt-1 text-xs font-normal text-red-600">{errors.received_date}</p>}
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Batch number
            <input value={batchNo} onChange={(e) => setBatchNo(e.target.value)} placeholder="Optional"
              className={`mt-1 ${input} ${ok}`} />
          </label>
        </div>

        {order && (
          <div>
            <p className="mb-1 text-sm font-medium text-slate-700">Quantities</p>
            {receipts.isPending ? (
              <p className="text-sm text-slate-500">Loading what was received so far...</p>
            ) : (
              <ItemRows columns={columns} rows={rows} onChange={setRows} errors={errors.rows ?? {}}
                canRemove={false} />
            )}
            <p className="mt-2 text-xs text-slate-400">
              Rejected shrimp is recorded but not added to stock. Leave "Receive now" empty to skip a count.
              The system refuses more than the order allows.
            </p>
          </div>
        )}

        <label className="block text-sm font-medium text-slate-700">
          Notes
          <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)}
            className={`mt-1 ${input} ${ok}`} />
        </label>

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50">Cancel</button>
          <button disabled={busy}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60">
            {busy ? "Saving..." : "Receive into stock"}
          </button>
        </div>
      </form>
    </Modal>
  );
}