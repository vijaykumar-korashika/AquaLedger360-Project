import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import DataTable from "../components/DataTable";
import MasterPage from "../components/MasterPage";
import ResourceForm from "../components/ResourceForm";
import { useToast } from "../components/Toasts";
import { Badge, Card, ErrorBox, Spinner } from "../components/ui";
import { useGrades } from "../hooks/useGrades";
import { usePagedList } from "../hooks/usePagedList";
import { formatKg, formatRate, isoDate } from "../lib/format";
import { validators } from "../lib/validators";

const RATE_TYPES = [{ value: "purchase", label: "Purchase" }, { value: "sell", label: "Selling" }];

const GRADE_FIELDS = [
  { name: "count_per_kg", label: "Count per kg", type: "number", step: "1", min: "1", required: true,
    rules: [validators.required, validators.positive], hint: "For example 20, 30, 40 or 50" },
  { name: "label", label: "Label" },
  { name: "reorder_level_kg", label: "Reorder level (kg)", type: "number", step: "0.01", min: "0",
    rules: [validators.nonNegative], hint: "Alert when available stock falls below this. 0 turns alerts off." },
];

function CurrentRates({ types }) {
  const { data, isPending, isError, error } = useQuery({
    queryKey: ["rates", "current"],
    queryFn: async () => (await api.get("/rates/current/")).data,
  });
  if (isPending) return <Spinner />;
  if (isError) return <ErrorBox error={error} />;

  const byGrade = {};
  data.forEach((rate) => {
    byGrade[rate.grade_count] ??= {};
    byGrade[rate.grade_count][rate.rate_type] = rate;
  });
  const grades = Object.keys(byGrade).map(Number).sort((a, b) => a - b);
  if (grades.length === 0) {
    return <Card><p className="text-sm text-slate-400">No rates have been set yet.</p></Card>;
  }
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {grades.map((grade) => (
        <Card key={grade}>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Count {grade}</p>
          {types.map((type) => {
            const rate = byGrade[grade][type.value];
            return (
              <div key={type.value} className="mt-2 flex items-baseline justify-between">
                <span className="text-sm text-slate-500">{type.label}</span>
                {rate ? (
                  <span className="text-lg font-semibold">
                    {formatRate(rate.rate_per_kg)}
                    <span className="text-xs font-normal text-slate-400"> /kg</span>
                  </span>
                ) : (
                  <span className="text-sm text-slate-400">Not set</span>
                )}
              </div>
            );
          })}
        </Card>
      ))}
    </div>
  );
}

function RateHistory({ types, canManage, onEdit }) {
  const grades = useGrades();
  const list = usePagedList("rates", {
    initialFilters: { rate_type: "", grade: "" },
    ordering: "-effective_date",
  });
  const today = isoDate(new Date());
  const columns = [
    { header: "Effective date", render: (r) => r.effective_date },
    { header: "Count", render: (r) => <span className="font-medium">{r.grade_count}</span> },
    { header: "Type", render: (r) => (
      <Badge tone={r.rate_type === "sell" ? "sky" : "amber"}>{r.rate_type === "sell" ? "Selling" : "Purchase"}</Badge>) },
    { header: "Rate per kg", render: (r) => formatRate(r.rate_per_kg) },
    { header: "", className: "text-right", render: (r) =>
      canManage && r.effective_date >= today ? (
        <button className="text-sm text-sky-600 hover:underline" onClick={() => onEdit(r)}>Edit</button>
      ) : null },
  ];
  const select = "rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-sky-500";
  return (
    <Card padded={false} title={null}>
      <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
        <select className={select} value={list.filters.rate_type}
          onChange={(e) => list.setFilter("rate_type", e.target.value)}>
          <option value="">All rate types</option>
          {types.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
        <select className={select} value={list.filters.grade}
          onChange={(e) => list.setFilter("grade", e.target.value)}>
          <option value="">All counts</option>
          {(grades.data ?? []).map((g) => <option key={g.id} value={g.id}>Count {g.count_per_kg}</option>)}
        </select>
      </div>
      <DataTable columns={columns} query={list.query} page={list.page} onPage={list.setPage}
        empty="No rates found." />
    </Card>
  );
}

function DailyRates() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const grades = useGrades();
  const [form, setForm] = useState(null); // null, "new" or a rate row
  const canManage = can("rate.manage");
  const types = RATE_TYPES.filter((t) =>
    t.value === "purchase" ? can("rate.purchase.view") : can("rate.sell.view"));

  const createFields = [
    { name: "grade", label: "Shrimp count", type: "select", required: true, rules: [validators.required],
      options: (grades.data ?? []).map((g) => ({ value: g.id, label: `Count ${g.count_per_kg}` })) },
    { name: "rate_type", label: "Rate type", type: "select", required: true, rules: [validators.required],
      options: types },
    { name: "effective_date", label: "Effective date", type: "date", min: isoDate(new Date()),
      required: true, rules: [validators.required], hint: "Today or later. Past rates are locked." },
    { name: "rate_per_kg", label: "Rate per kg (INR)", type: "number", step: "0.01", min: "0.01",
      required: true, rules: [validators.required, validators.positive] },
  ];
  const editFields = createFields.filter((f) => f.name === "rate_per_kg");

  const save = async (values) => {
    if (form === "new") await api.post("/rates/", values);
    else await api.patch(`/rates/${form.id}/`, { rate_per_kg: values.rate_per_kg });
    await queryClient.invalidateQueries({ queryKey: ["rates"] });
    toast("Rate saved");
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold">Current rates</h2>
        {canManage && (
          <button onClick={() => setForm("new")}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700">
            <Plus size={16} /> Set rate
          </button>
        )}
      </div>
      <CurrentRates types={types} />
      <h2 className="text-base font-semibold">Rate history</h2>
      <RateHistory types={types} canManage={canManage} onEdit={setForm} />
      {form && (
        <ResourceForm
          title={form === "new" ? "Set a daily rate" : `Edit rate: count ${form.grade_count}`}
          fields={form === "new" ? createFields : editFields}
          initial={form === "new" ? { effective_date: isoDate(new Date()) } : form}
          onSubmit={save} onClose={() => setForm(null)}
        />
      )}
    </div>
  );
}

function GradesTab() {
  const { can } = useAuth();
  const columns = [
    { header: "Count per kg", render: (r) => <span className="font-medium">{r.count_per_kg}</span> },
    { header: "Label", render: (r) => r.label || "-" },
    { header: "Reorder level", render: (r) =>
      Number(r.reorder_level_kg) > 0 ? formatKg(r.reorder_level_kg) : <span className="text-slate-400">Alerts off</span> },
    { header: "Status", render: (r) => (
      <Badge tone={r.is_active ? "green" : "slate"}>{r.is_active ? "Active" : "Inactive"}</Badge>) },
  ];
  return (
    <MasterPage title="Shrimp grades" description="Size counts the business buys and sells"
      resource="grades" singular="grade" columns={columns} fields={GRADE_FIELDS}
      canManage={can("catalog.manage")} />
  );
}

export default function RatesPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState("rates");
  const tabs = [
    { id: "rates", label: "Daily rates" },
    ...(can("catalog.view") ? [{ id: "grades", label: "Shrimp grades" }] : []),
  ];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Rates and grades</h1>
        <p className="text-sm text-slate-500">Daily purchase and selling prices per shrimp count</p>
      </div>
      <div className="flex gap-1 border-b border-slate-200">
        {tabs.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === t.id ? "border-sky-600 text-sky-700" : "border-transparent text-slate-500 hover:text-slate-700"}`}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "rates" ? <DailyRates /> : <GradesTab />}
    </div>
  );
}