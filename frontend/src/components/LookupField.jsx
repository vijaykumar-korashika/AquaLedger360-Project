import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { api } from "../api/client";
import { useDebounced } from "../hooks/usePagedList";
import { cleanParams } from "../lib/params";

export default function LookupField({
  endpoint, params = {}, value, onChange, labelOf, placeholder = "Type to search...", error, disabled,
}) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const search = useDebounced(text);
  const { data = [] } = useQuery({
    queryKey: [endpoint, "lookup", params, search],
    queryFn: async () =>
      (await api.get(`/${endpoint}/`, { params: cleanParams({ ...params, search }) })).data.results,
    enabled: open,
  });
  const border = error ? "border-red-400" : "border-slate-300";

  if (value) {
    return (
      <div className={`flex items-center justify-between rounded-lg border ${border} bg-white px-3 py-2 text-sm`}>
        <span>{labelOf(value)}</span>
        {!disabled && (
          <button type="button" aria-label="Clear" onClick={() => onChange(null)}
            className="text-slate-400 hover:text-slate-600"><X size={14} /></button>
        )}
      </div>
    );
  }
  return (
    <div className="relative">
      <input value={text} placeholder={placeholder}
        onChange={(e) => { setText(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        className={`w-full rounded-lg border ${border} bg-white px-3 py-2 text-sm outline-none focus:border-sky-500 focus:ring-4 focus:ring-sky-100`} />
      {open && (
        <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg">
          {data.map((row) => (
            <li key={row.id}>
              <button type="button" onMouseDown={() => { onChange(row); setOpen(false); setText(""); }}
                className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50">
                {labelOf(row)}
              </button>
            </li>
          ))}
          {data.length === 0 && <li className="px-3 py-2 text-sm text-slate-400">No matches</li>}
        </ul>
      )}
    </div>
  );
}