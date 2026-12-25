import { useAuth } from "../auth/AuthContext";
import MasterPage from "../components/MasterPage";
import { StatusBadge } from "../components/ui";
import { validators } from "../lib/validators";

const FIELDS = [
  { name: "name", label: "Farmer name", required: true, rules: [validators.required] },
  { name: "phone", label: "Mobile number", type: "tel", required: true,
    rules: [validators.required, validators.phone], hint: "10 digits, starting with 6 to 9" },
  { name: "village", label: "Village", required: true, rules: [validators.required] },
  { name: "address", label: "Address", type: "textarea", full: true },
];

const COLUMNS = [
  { header: "Farmer", render: (r) => (
    <div>
      <p className="font-medium">{r.name}</p>
      <p className="text-xs text-slate-500">{r.code} · {r.phone}</p>
    </div>) },
  { header: "Village", render: (r) => r.village },
  { header: "Status", render: (r) => <StatusBadge active={r.is_active} /> },
];

export default function FarmersPage() {
  const { can } = useAuth();
  return (
    <MasterPage
      title="Farmers" description="Suppliers who sell shrimp to the business" resource="farmers"
      singular="farmer" columns={COLUMNS} fields={FIELDS} canManage={can("farmer.manage")}
      searchPlaceholder="Search name, phone, code or village"
    />
  );
}