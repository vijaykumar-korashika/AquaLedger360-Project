import { Plus, Trash2 } from "lucide-react";

const cell = "w-full rounded-md border bg-white px-2 py-1.5 text-sm outline-none focus:ring-2";
const cellClass = (error) =>
  `${cell} ${error ? "border-red-400 focus:ring-red-100" : "border-slate-300 focus:border-sky-500 focus:ring-sky-100"}`;

function Cell({ column, row, error, onChange }) {
  const placeholder =
    typeof column.placeholder === "function" ? column.placeholder(row) : column.placeholder;
  if (column.type === "select") {
    return (
      <select value={row[column.name]} className={cellClass(error)} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select...</option>
        {column.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    );
  }
  return (
    <input type="number" inputMode="decimal" min={column.min ?? "0"} step={column.step ?? "0.01"}
      value={row[column.name]} placeholder={placeholder} className={cellClass(error)}
      onWheel={(e) => e.target.blur()} onChange={(e) => onChange(e.target.value)} />
  );
}

export default function ItemRows({
  columns, rows, onChange, errors = {}, onAdd, canRemove = true, addLabel = "Add line", footer,
}) {
  const update = (index, name, value) =>
    onChange(rows.map((row, i) => (i === index ? { ...row, [name]: value } : row)));

  return (
    <div>
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              {columns.map((c) => <th key={c.name} className="px-3 py-2 font-medium">{c.label}</th>)}
              <th className="w-10" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row, index) => (
              <tr key={index} className="align-top">
                {columns.map((c) => (
                  <td key={c.name} className="px-3 py-2">
                    {c.render ? c.render(row, index) : (
                      <Cell column={c} row={row} error={errors[index]?.[c.name]}
                        onChange={(value) => update(index, c.name, value)} />
                    )}
                    {errors[index]?.[c.name] && (
                      <p className="mt-1 text-xs text-red-600">{errors[index][c.name]}</p>
                    )}
                  </td>
                ))}
                <td className="px-2 py-2 text-right">
                  {canRemove && rows.length > 1 && (
                    <button type="button" aria-label="Remove line"
                      onClick={() => onChange(rows.filter((_, j) => j !== index))}
                      className="rounded p-1 text-slate-400 hover:text-red-600">
                      <Trash2 size={16} />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex items-center justify-between">
        {onAdd ? (
          <button type="button" onClick={onAdd}
            className="inline-flex items-center gap-1 text-sm text-sky-600 hover:underline">
            <Plus size={14} /> {addLabel}
          </button>
        ) : <span />}
        {footer}
      </div>
    </div>
  );
}