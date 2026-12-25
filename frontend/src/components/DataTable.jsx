import { ChevronLeft, ChevronRight } from "lucide-react";
import { ErrorBox, Spinner } from "./ui";

export const PAGE_SIZE = 20; // matches the backend

export default function DataTable({ columns, query, page, onPage, empty = "Nothing found." }) {
  if (query.isPending) return <div className="p-6"><Spinner /></div>;
  if (query.isError) return <div className="p-4"><ErrorBox error={query.error} /></div>;

  const { results, count } = query.data;
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              {columns.map((c, i) => (
                <th key={i} className={`px-4 py-3 font-medium ${c.className ?? ""}`}>{c.header}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {results.map((row) => (
              <tr key={row.id} className="hover:bg-slate-50">
                {columns.map((c, i) => (
                  <td key={i} className={`px-4 py-3 ${c.className ?? ""}`}>{c.render(row)}</td>
                ))}
              </tr>
            ))}
            {results.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-4 py-10 text-center text-slate-400">{empty}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
        <span>
          {count} record{count === 1 ? "" : "s"}
          {query.isFetching ? " · updating..." : ""}
        </span>
        <div className="flex items-center gap-2">
          <button onClick={() => onPage(page - 1)} disabled={page <= 1}
            className="rounded p-1 hover:bg-slate-100 disabled:opacity-30" aria-label="Previous page">
            <ChevronLeft size={18} />
          </button>
          <span>Page {page} of {pages}</span>
          <button onClick={() => onPage(page + 1)} disabled={page >= pages}
            className="rounded p-1 hover:bg-slate-100 disabled:opacity-30" aria-label="Next page">
            <ChevronRight size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}