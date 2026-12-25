export const ROLE_LABELS = {
  super_admin: "Super admin",
  owner: "Owner",
  purchase_manager: "Purchase manager",
  warehouse_manager: "Warehouse manager",
  sales_manager: "Sales manager",
  accounts_manager: "Accounts manager",
  delivery_manager: "Delivery manager",
  customer: "Customer",
  farmer: "Farmer",
};

export const roleLabel = (role) => ROLE_LABELS[role] ?? String(role).replaceAll("_", " ");
export const ROLE_OPTIONS = Object.entries(ROLE_LABELS).map(([value, label]) => ({ value, label }));