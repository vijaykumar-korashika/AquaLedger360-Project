import { useState } from "react";
import { fieldErrorsFrom } from "../lib/forms";
import { validate } from "../lib/validators";
import Modal from "./Modal";

const base = "w-full rounded-lg border bg-white px-3 py-2 text-sm outline-none transition focus:ring-4";
const inputClass = (error) =>
  `${base} ${error ? "border-red-400 focus:border-red-500 focus:ring-red-100" : "border-slate-300 focus:border-sky-500 focus:ring-sky-100"}`;

function Control({ field, value, error, onChange }) {
  const common = {
    id: field.name,
    value,
    disabled: field.readOnly,
    placeholder: field.placeholder,
    className: inputClass(error),
  };
  if (field.type === "select") {
    return (
      <select {...common} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select...</option>
        {field.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    );
  }
  if (field.type === "textarea") {
    return <textarea {...common} rows={3} onChange={(e) => onChange(e.target.value)} />;
  }
  return (
    <input {...common} type={field.type ?? "text"} step={field.step} min={field.min}
      onChange={(e) => onChange(e.target.value)} />
  );
}

export default function ResourceForm({ title, fields, initial = {}, onSubmit, onClose, submitLabel = "Save" }) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(fields.map((f) => [f.name, initial[f.name] ?? (f.type === "checkbox" ? false : "")])),
  );
  const [errors, setErrors] = useState({});
  const [general, setGeneral] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (name, value) => {
    setValues((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: undefined }));
  };

  const submit = async (event) => {
    event.preventDefault();
    const clientErrors = validate(fields, values);
    if (Object.keys(clientErrors).length) {
      setErrors(clientErrors);
      return;
    }
    setBusy(true);
    setGeneral("");
    try {
      await onSubmit(values);
      onClose();
    } catch (error) {
      const { errors: serverErrors, general: message } = fieldErrorsFrom(error);
      const known = new Set(fields.map((f) => f.name));
      const unplaced = Object.entries(serverErrors)
        .filter(([name]) => !known.has(name))
        .map(([name, text]) => `${name}: ${text}`);
      setErrors(serverErrors);
      setGeneral([message, ...unplaced].filter(Boolean).join(" | "));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={title} onClose={onClose} wide={fields.length > 3}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {general && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {general}
          </div>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          {fields.map((field) =>
            field.type === "checkbox" ? (
              <label key={field.name} className="flex items-center gap-2 text-sm md:col-span-2">
                <input type="checkbox" checked={values[field.name]}
                  onChange={(e) => set(field.name, e.target.checked)} />
                {field.label}
              </label>
            ) : (
              <label key={field.name}
                className={`block text-sm font-medium text-slate-700 ${field.full ? "md:col-span-2" : ""}`}>
                {field.label}
                {field.required && <span className="text-red-500"> *</span>}
                <div className="mt-1">
                  <Control field={field} value={values[field.name]} error={errors[field.name]}
                    onChange={(v) => set(field.name, v)} />
                </div>
                {errors[field.name] && <p className="mt-1 text-xs font-normal text-red-600">{errors[field.name]}</p>}
                {field.hint && !errors[field.name] && (
                  <p className="mt-1 text-xs font-normal text-slate-400">{field.hint}</p>
                )}
              </label>
            ),
          )}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50">
            Cancel
          </button>
          <button disabled={busy}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60">
            {busy ? "Saving..." : submitLabel}
          </button>
        </div>
      </form>
    </Modal>
  );
}