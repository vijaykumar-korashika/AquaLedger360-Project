import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useGrades } from "../hooks/useGrades";
import { fieldErrorsFrom, itemErrorsFrom } from "../lib/forms";
import { formatRate, isoDate } from "../lib/format";
import { emptyRow, estimateTotal, lineAmount, toOrderPayload, validateOrderRows } from "../lib/purchasing";
import ItemRows from "./ItemRows";
import LookupField from "./LookupField";
import Modal from "./Modal";

const input = "w-full rounded-lg border bg-white px-3 py-2 text-sm outline-none focus:ring-4";
const ok = "border-slate-300 focus:border-sky-500 focus:ring-sky-100";
const bad = "border-red-400 focus:border-red-500 focus:ring-red-100";

const farmerLabel = (f) => `${f.name}${f.code ? ` (${f.code})` : ""}${f.village ? ` · ${f.village}` : ""}`;

export default function PurchaseOrderForm({ order, onClose, onSaved }) {
  const queryClient = useQueryClient();
  const today = isoDate(new Date());
  const grades = useGrades();
  const rates = useQuery({
    queryKey: ["rates", "current", "purchase"],
    queryFn: async () => (await api.get("/rates/current/", { params: { rate_type: "purchase" } })).data,
  });
  const rateByGrade = Object.fromEntries((rates.data ?? []).map((r) => [r.grade, r.rate_per_kg]));

  const [farmer, setFarmer] = useState(order ? { id: order.farmer, name: order.farmer_name } : null);
  const [date, setDate] = useState(order?.purchase_date ?? today);
  const [notes, setNotes] = useState(order?.notes ?? "");
  const [rows, setRows] = useState(
    order
      ? order.items.map((i) => ({ grade: i.grade, quantity_kg: i.quantity_kg, rate_per_kg: i.rate_per_kg }))
      : [emptyRow()],
  );
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const { total, complete } = estimateTotal(rows, rateByGrade);
  const gradeOptions = (grades.data ?? []).map((g) => ({ value: g.id, label: `Count ${g.count_per_kg}` }));
  const columns = [
    { name: "grade", label: "Count", type: "select", options: gradeOptions },
    { name: "quantity_kg", label: "Quantity (kg)", placeholder: "0.00" },
    { name: "rate_per_kg", label: "Rate per kg",
      placeholder: (row) => (rateByGrade[row.grade] ? `Auto: ${formatRate(rateByGrade[row.grade])}` : "Enter rate") },
    { name: "amount", label: "Amount", render: (row) => {
      const amount = lineAmount(row, rateByGrade[row.grade]);
      return <span className="block py-1.5 text-right">{amount === null ? "-" : formatRate(amount)}</span>;
    } },
  ];

  const submit = async (event) => {
    event.preventDefault();
    const problems = {};
    if (!farmer) problems.farmer = "Choose a farmer.";
    if (!date) problems.purchase_date = "Choose the purchase date.";
    else if (date > today) problems.purchase_date = "Cannot be in the future.";
    const rowProblems = validateOrderRows(rows);
    if (Object.keys(problems).length || Object.keys(rowProblems).length) {
      setErrors({ ...problems, rows: rowProblems });
      return;
    }
    setBusy(true);
    setErrors({});
    try {
      const payload = toOrderPayload({ farmer: farmer.id, purchase_date: date, notes }, rows);
      const { data } = order
        ? await api.patch(`/purchase-orders/${order.id}/`, payload)
        : await api.post("/purchase-orders/", payload);
      await queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
      onSaved(data);
    } catch (error) {
      const { errors: fieldErrors, general } = fieldErrorsFrom(error);
      const { rows: serverRows, messages } = itemErrorsFrom(error);
      delete fieldErrors.items;
      setErrors({ ...fieldErrors, rows: serverRows, general: [general, ...messages].filter(Boolean).join(" | ") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={order ? `Edit ${order.po_number}` : "New purchase order"} size="xl" onClose={onClose}>
      <form onSubmit={submit} noValidate className="space-y-5">
        {errors.general && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {errors.general}
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <p className="mb-1 text-sm font-medium text-slate-700">Farmer <span className="text-red-500">*</span></p>
            <LookupField endpoint="farmers" params={{ is_active: "true" }} value={farmer}
              onChange={setFarmer} labelOf={farmerLabel} error={errors.farmer}
              placeholder="Search by name, phone or village" />
            {errors.farmer && <p className="mt-1 text-xs text-red-600">{errors.farmer}</p>}
          </div>
          <label className="block text-sm font-medium text-slate-700">
            Purchase date <span className="text-red-500">*</span>
            <input type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)}
              className={`mt-1 ${input} ${errors.purchase_date ? bad : ok}`} />
            {errors.purchase_date && <p className="mt-1 text-xs font-normal text-red-600">{errors.purchase_date}</p>}
          </label>
        </div>

        <div>
          <p className="mb-1 text-sm font-medium text-slate-700">Items</p>
          <ItemRows
            columns={columns} rows={rows} onChange={setRows} errors={errors.rows ?? {}}
            onAdd={() => setRows([...rows, emptyRow()])} addLabel="Add another count"
            footer={
              <span className="text-sm text-slate-600">
                Estimated total <b>{formatRate(total)}</b>
                {!complete && <span className="text-slate-400"> (some lines have no rate yet)</span>}
              </span>
            }
          />
          <p className="mt-2 text-xs text-slate-400">Leave the rate blank to use today's purchase rate.</p>
        </div>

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
            {busy ? "Saving..." : order ? "Save changes" : "Create order"}
          </button>
        </div>
      </form>
    </Modal>
  );
}