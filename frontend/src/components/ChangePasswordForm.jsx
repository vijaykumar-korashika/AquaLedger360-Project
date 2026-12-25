import { useState } from "react";
import { Check, Circle } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { fieldErrorsFrom } from "../lib/forms";
import { passwordChecks, validatePasswordChange } from "../lib/passwords";
import { useToast } from "./Toasts";

const input =
  "mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm outline-none focus:ring-4";
const ok = "border-slate-300 focus:border-sky-500 focus:ring-sky-100";
const bad = "border-red-400 focus:border-red-500 focus:ring-red-100";

export default function ChangePasswordForm({ onDone }) {
  const { changePassword } = useAuth();
  const toast = useToast();
  const [values, setValues] = useState({ current: "", next: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [general, setGeneral] = useState("");
  const [busy, setBusy] = useState(false);
  const checks = passwordChecks(values);

  const set = (name) => (event) => {
    setValues((current) => ({ ...current, [name]: event.target.value }));
    setErrors((current) => ({ ...current, [name]: undefined }));
  };

  const submit = async (event) => {
    event.preventDefault();
    const problems = validatePasswordChange(values);
    if (Object.keys(problems).length) {
      setErrors(problems);
      return;
    }
    setBusy(true);
    setGeneral("");
    try {
      await changePassword(values.current, values.next);
      toast("Password changed");
      setValues({ current: "", next: "", confirm: "" });
      onDone?.();
    } catch (error) {
      const { errors: server, general: message } = fieldErrorsFrom(error);
      setErrors({ current: server.current_password, next: server.new_password });
      setGeneral(message);
    } finally {
      setBusy(false);
    }
  };

  const field = (name, label, autoComplete) => (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <input type="password" autoComplete={autoComplete} value={values[name]} onChange={set(name)}
        className={`${input} ${errors[name] ? bad : ok}`} />
      {errors[name] && <p className="mt-1 text-xs font-normal text-red-600">{errors[name]}</p>}
    </label>
  );

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {general && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {general}
        </div>
      )}
      {field("current", "Current password", "current-password")}
      {field("next", "New password", "new-password")}
      <ul className="space-y-1 text-xs">
        {checks.map((c) => (
          <li key={c.id} className={`flex items-center gap-2 ${c.ok ? "text-emerald-600" : "text-slate-400"}`}>
            {c.ok ? <Check size={14} /> : <Circle size={14} />} {c.label}
          </li>
        ))}
      </ul>
      {field("confirm", "Confirm new password", "new-password")}
      <button disabled={busy}
        className="w-full rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60">
        {busy ? "Saving..." : "Change password"}
      </button>
    </form>
  );
}