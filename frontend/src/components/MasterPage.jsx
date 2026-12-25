import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { api } from "../api/client";
import { usePagedList } from "../hooks/usePagedList";
import ConfirmDialog from "./ConfirmDialog";
import DataTable from "./DataTable";
import ResourceForm from "./ResourceForm";
import { useToast } from "./Toasts";
import { Card } from "./ui";

const STATUS_FILTER = {
  name: "is_active",
  label: "All statuses",
  options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }],
};

export default function MasterPage({
  title, description, resource, singular, columns, fields, canManage,
  searchPlaceholder, filters = [STATUS_FILTER], toPayload = (values) => values,
  extraActions, onSaved, canToggle = () => true,
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const list = usePagedList(resource, {
    initialFilters: Object.fromEntries(filters.map((f) => [f.name, ""])),
  });
  const [editing, setEditing] = useState(null); // null, "new" or a row
  const [toggling, setToggling] = useState(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: [resource] });
  const label = singular[0].toUpperCase() + singular.slice(1);

  const save = async (values) => {
    const isNew = editing === "new";
    const payload = toPayload(values, isNew ? null : editing);
    const response = isNew
      ? await api.post(`/${resource}/`, payload)
      : await api.patch(`/${resource}/${editing.id}/`, payload);
    await refresh();
    onSaved?.(response.data, isNew);
    toast(`${label} saved`);
  };

  const toggleActive = async () => {
    await api.patch(`/${resource}/${toggling.id}/`, { is_active: !toggling.is_active });
    await refresh();
    toast(`${label} ${toggling.is_active ? "deactivated" : "activated"}`);
  };

  const actions = {
    header: "",
    className: "text-right whitespace-nowrap",
    render: (row) => (
      <div className="flex justify-end gap-4 text-sm">
        {extraActions?.(row)}
        {canManage && (
          <button className="text-sky-600 hover:underline" onClick={() => setEditing(row)}>Edit</button>
        )}
        {canManage && canToggle(row) && (
          <button className="text-slate-500 hover:underline" onClick={() => setToggling(row)}>
            {row.is_active ? "Deactivate" : "Activate"}
          </button>
        )}
      </div>
    ),
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{title}</h1>
          {description && <p className="text-sm text-slate-500">{description}</p>}
        </div>
        {canManage && (
          <button onClick={() => setEditing("new")}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700">
            <Plus size={16} /> New {singular}
          </button>
        )}
      </div>

      <Card padded={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          {searchPlaceholder && (
            <div className="relative min-w-60 flex-1">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input value={list.search} onChange={(e) => list.setSearch(e.target.value)}
                placeholder={searchPlaceholder}
                className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-sky-500 focus:ring-4 focus:ring-sky-100" />
            </div>
          )}
          {filters.map((filter) => (
            <select key={filter.name} value={list.filters[filter.name]}
              onChange={(e) => list.setFilter(filter.name, e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-sky-500">
              <option value="">{filter.label}</option>
              {filter.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ))}
        </div>
        <DataTable columns={[...columns, actions]} query={list.query} page={list.page}
          onPage={list.setPage} empty={`No ${singular}s found.`} />
      </Card>

      {editing && (
        <ResourceForm
          title={editing === "new" ? `New ${singular}` : `Edit ${singular}`}
          fields={typeof fields === "function" ? fields(editing) : fields}
          initial={editing === "new" ? {} : editing}
          onSubmit={save}
          onClose={() => setEditing(null)}
        />
      )}
      {toggling && (
        <ConfirmDialog
          title={`${toggling.is_active ? "Deactivate" : "Activate"} ${singular}`}
          message={toggling.is_active
            ? `This ${singular} will no longer be offered for new transactions. Existing records are kept.`
            : `This ${singular} will be available for new transactions again.`}
          confirmLabel={toggling.is_active ? "Deactivate" : "Activate"}
          onConfirm={toggleActive}
          onClose={() => setToggling(null)}
        />
      )}
    </div>
  );
}