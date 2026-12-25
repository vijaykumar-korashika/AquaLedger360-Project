import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import ConfirmDialog from "../components/ConfirmDialog";
import MasterPage from "../components/MasterPage";
import TempPasswordDialog from "../components/TempPasswordDialog";
import { Badge, StatusBadge } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { ROLE_OPTIONS, roleLabel } from "../lib/roles";
import { validators } from "../lib/validators";

export default function UsersPage() {
  const { user: me, can } = useAuth();
  const queryClient = useQueryClient();
  const [reveal, setReveal] = useState(null);     // { title, password }
  const [resetting, setResetting] = useState(null);

  const roles = useQuery({
    queryKey: ["users", "roles"],
    queryFn: async () => (await api.get("/users/roles/")).data, // only roles I may assign
    enabled: can("user.manage"),
  });

  const fields = (editing) => {
    const isNew = editing === "new";
    let options = roles.data ?? [];
    if (!isNew && !options.some((r) => r.value === editing.role)) {
      options = [{ value: editing.role, label: roleLabel(editing.role) }, ...options];
    }
    return [
      { name: "full_name", label: "Full name", required: true, rules: [validators.required] },
      { name: "email", label: "Email (used to sign in)", type: "email", required: true,
        readOnly: !isNew, rules: [validators.required, validators.email],
        hint: isNew ? "Cannot be changed later." : undefined },
      { name: "phone", label: "Mobile number", type: "tel", rules: [validators.phone] },
      { name: "role", label: "Role", type: "select", required: true, rules: [validators.required],
        readOnly: !isNew && editing.id === me.id, options,
        hint: !isNew && editing.id === me.id ? "You cannot change your own role." : undefined },
    ];
  };

  const toPayload = (values, original) =>
    original
      ? { full_name: values.full_name, phone: values.phone,
          ...(values.role !== original.role ? { role: values.role } : {}) }
      : { full_name: values.full_name, email: values.email.trim().toLowerCase(),
          phone: values.phone, role: values.role };

  const columns = [
    { header: "User", render: (r) => (
      <div>
        <p className="font-medium">
          {r.full_name}
          {r.id === me.id && <span className="ml-2 text-xs font-normal text-slate-400">(you)</span>}
        </p>
        <p className="text-xs text-slate-500">{r.email}</p>
      </div>) },
    { header: "Role", render: (r) => (
      <Badge tone={r.role === "owner" || r.role === "super_admin" ? "sky" : "slate"}>{roleLabel(r.role)}</Badge>) },
    { header: "Mobile", render: (r) => r.phone || "-" },
    { header: "Last sign-in", render: (r) => (r.last_login ? formatDateTime(r.last_login) : "Never") },
    { header: "Status", render: (r) => (
      <div className="flex flex-wrap gap-1">
        <StatusBadge active={r.is_active} />
        {r.must_change_password && <Badge tone="amber">Password change pending</Badge>}
      </div>) },
  ];

  const reset = async () => {
    const { data } = await api.post(`/users/${resetting.id}/reset-password/`);
    await queryClient.invalidateQueries({ queryKey: ["users"] });
    setReveal({ title: `New temporary password: ${resetting.full_name}`, password: data.temporary_password });
  };

  return (
    <>
      <MasterPage
        title="Users" description="Staff accounts and what each person may do"
        resource="users" singular="user" columns={columns} fields={fields}
        canManage={can("user.manage")} searchPlaceholder="Search name, email or mobile"
        filters={[
          { name: "role", label: "All roles", options: ROLE_OPTIONS },
          { name: "is_active", label: "All statuses",
            options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        ]}
        toPayload={toPayload}
        canToggle={(row) => row.id !== me.id}
        onSaved={(data, isNew) =>
          isNew && setReveal({ title: `User created: ${data.full_name}`, password: data.temporary_password })}
        extraActions={(row) =>
          can("user.manage") && row.id !== me.id && (
            <button className="text-amber-700 hover:underline" onClick={() => setResetting(row)}>
              Reset password
            </button>
          )}
      />
      {resetting && (
        <ConfirmDialog
          title={`Reset password: ${resetting.full_name}`} confirmLabel="Reset password"
          message="A new temporary password will be created and every current sign-in of this user will end. They must choose a new password at their next sign-in."
          onConfirm={reset} onClose={() => setResetting(null)}
        />
      )}
      {reveal && <TempPasswordDialog title={reveal.title} password={reveal.password} onClose={() => setReveal(null)} />}
    </>
  );
}