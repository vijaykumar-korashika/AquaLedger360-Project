import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import MasterPage from "../components/MasterPage";
import ResourceForm from "../components/ResourceForm";
import { useToast } from "../components/Toasts";
import { Badge, StatusBadge } from "../components/ui";
import { formatINR, titleCase } from "../lib/format";
import { validators } from "../lib/validators";

const FIELDS = [
  { name: "name", label: "Customer name", required: true, rules: [validators.required] },
  { name: "phone", label: "Mobile number", type: "tel", required: true,
    rules: [validators.required, validators.phone], hint: "10 digits, starting with 6 to 9" },
  { name: "customer_type", label: "Customer type", type: "select", required: true,
    rules: [validators.required],
    options: [{ value: "wholesale", label: "Wholesale" }, { value: "retail", label: "Retail" }] },
  { name: "city", label: "City" },
  { name: "gst_number", label: "GSTIN", rules: [validators.gstin], hint: "Optional" },
  { name: "address", label: "Address", type: "textarea", full: true },
];

const CREDIT_FIELDS = [
  { name: "credit_limit", label: "Credit limit (INR)", type: "number", step: "0.01", min: "0",
    required: true, rules: [validators.required, validators.nonNegative],
    hint: "0 means a cash customer: orders must be fully paid before dispatch." },
];

const FILTERS = [
  { name: "customer_type", label: "All types",
    options: [{ value: "wholesale", label: "Wholesale" }, { value: "retail", label: "Retail" }] },
  { name: "is_active", label: "All statuses",
    options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
];

export default function CustomersPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [creditFor, setCreditFor] = useState(null);

  const columns = [
    { header: "Customer", render: (r) => (
      <div>
        <p className="font-medium">{r.name}</p>
        <p className="text-xs text-slate-500">{r.code} · {r.phone}</p>
      </div>) },
    { header: "Type", render: (r) => (
      <Badge tone={r.customer_type === "wholesale" ? "sky" : "amber"}>{titleCase(r.customer_type)}</Badge>) },
    { header: "City", render: (r) => r.city || "-" },
    { header: "Credit limit", render: (r) =>
      Number(r.credit_limit) > 0 ? formatINR(r.credit_limit) : <span className="text-slate-400">Cash only</span> },
    { header: "Status", render: (r) => <StatusBadge active={r.is_active} /> },
  ];

  const saveCredit = async (values) => {
    await api.post(`/customers/${creditFor.id}/credit-limit/`, { credit_limit: values.credit_limit });
    await queryClient.invalidateQueries({ queryKey: ["customers"] });
    toast("Credit limit updated");
  };

  return (
    <>
      <MasterPage
        title="Customers" description="Wholesale and retail buyers" resource="customers"
        singular="customer" columns={columns} fields={FIELDS} filters={FILTERS}
        canManage={can("customer.manage")} searchPlaceholder="Search name, phone, code or city"
        toPayload={(v) => ({ ...v, gst_number: v.gst_number.trim().toUpperCase() })}
        extraActions={(row) =>
          can("customer.credit.manage") && (
            <button className="text-emerald-700 hover:underline" onClick={() => setCreditFor(row)}>
              Credit limit
            </button>
          )}
      />
      {creditFor && (
        <ResourceForm
          title={`Credit limit: ${creditFor.name}`} fields={CREDIT_FIELDS} initial={creditFor}
          onSubmit={saveCredit} onClose={() => setCreditFor(null)}
        />
      )}
    </>
  );
}