import {
  Boxes, ClipboardList, FileClock, IndianRupee, LayoutDashboard, PackageCheck, Scale,
  ShieldCheck, ShoppingCart, Tags, TrendingUp, Truck, UserCog, Users, Fish, Receipt, Bell,
} from "lucide-react";

// `any`: the user needs at least one of these permissions (null = everyone).
export const NAV_ITEMS = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard, any: null, group: "Main" },
  { label: "Notifications", path: "/notifications", icon: Bell, any: null, group: "Main" },

  { label: "Sales orders", path: "/sales-orders", icon: ClipboardList, any: ["sales.view"], group: "Operations" },
  { label: "Dispatch", path: "/dispatches", icon: Truck, any: ["delivery.view"], group: "Operations" },
  { label: "Purchase orders", path: "/purchase-orders", icon: ShoppingCart, any: ["purchase.view"], group: "Operations" },
  { label: "Goods receipts", path: "/goods-receipts", icon: PackageCheck, any: ["receipt.view"], group: "Operations" },
  { label: "Stock", path: "/stock", icon: Boxes, any: ["inventory.view"], group: "Operations" },
  { label: "Stock ledger", path: "/stock-ledger", icon: FileClock, any: ["ledger.view"], group: "Operations" },

  { label: "Customers", path: "/customers", icon: Users, any: ["customer.view"], group: "Parties" },
  { label: "Farmers", path: "/farmers", icon: Fish, any: ["farmer.view"], group: "Parties" },
  { label: "Rates", path: "/rates", icon: Tags, any: ["rate.purchase.view", "rate.sell.view"], group: "Parties" },

  { label: "Payments", path: "/payments", icon: IndianRupee, any: ["finance.view"], group: "Finance" },
  { label: "Dues", path: "/dues", icon: Scale, any: ["finance.view"], group: "Finance" },
  { label: "Expenses", path: "/expenses", icon: Receipt, any: ["expense.view"], group: "Finance" },
  { label: "Reports", path: "/reports", icon: TrendingUp, any: ["report.view"], group: "Finance" },

  { label: "Audit log", path: "/audit-log", icon: ShieldCheck, any: ["audit.view"], group: "Admin" },
  { label: "Users", path: "/users", icon: UserCog, any: ["user.view"], group: "Admin" },
];

export const visibleNav = (items, canAny) => items.filter((item) => canAny(item.any));