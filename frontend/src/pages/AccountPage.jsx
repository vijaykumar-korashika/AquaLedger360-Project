import { useAuth } from "../auth/AuthContext";
import ChangePasswordForm from "../components/ChangePasswordForm";
import { Card } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { roleLabel } from "../lib/roles";

export default function AccountPage() {
  const { user } = useAuth();
  const rows = [
    ["Name", user.full_name],
    ["Email", user.email],
    ["Role", roleLabel(user.role)],
    ["Mobile", user.phone || "-"],
    ["Last sign-in", user.last_login ? formatDateTime(user.last_login) : "-"],
  ];
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">My account</h1>
        <p className="text-sm text-slate-500">Your details and password</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Profile">
          <dl className="divide-y divide-slate-100 text-sm">
            {rows.map(([label, value]) => (
              <div key={label} className="flex justify-between py-2">
                <dt className="text-slate-500">{label}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-xs text-slate-400">To change your name, email or role, ask your administrator.</p>
        </Card>
        <Card title="Change password">
          <ChangePasswordForm />
        </Card>
      </div>
    </div>
  );
}