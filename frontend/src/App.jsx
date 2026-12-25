import { Route, Routes } from "react-router-dom";
import { ProtectedRoute, RequirePermission } from "./auth/guards";
import Layout from "./components/Layout";
import { NAV_ITEMS } from "./config/navigation";
import AccountPage from "./pages/AccountPage";
import CustomersPage from "./pages/CustomersPage";
import DashboardPage from "./pages/DashboardPage";
import FarmersPage from "./pages/FarmersPage";
import GoodsReceiptsPage from "./pages/GoodsReceiptsPage";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";
import NotificationsPage from "./pages/NotificationsPage";
import PlaceholderPage from "./pages/PlaceholderPage";
import PurchaseOrderDetailPage from "./pages/PurchaseOrderDetailPage";
import PurchaseOrdersPage from "./pages/PurchaseOrdersPage";
import RatesPage from "./pages/RatesPage";
import UsersPage from "./pages/UsersPage";

// Screens built so far. Every other menu item shows a placeholder until its step.
const PAGES = {
  "/customers": CustomersPage,
  "/farmers": FarmersPage,
  "/rates": RatesPage,
  "/purchase-orders": PurchaseOrdersPage,
  "/goods-receipts": GoodsReceiptsPage,
  "/users": UsersPage,
};
const HANDLED_ELSEWHERE = new Set(["/", "/notifications"]);

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="account" element={<AccountPage />} />
          <Route
            path="purchase-orders/:id"
            element={
              <RequirePermission anyOf={["purchase.view"]}>
                <PurchaseOrderDetailPage />
              </RequirePermission>
            }
          />
          {NAV_ITEMS.filter((item) => !HANDLED_ELSEWHERE.has(item.path)).map((item) => {
            const Page = PAGES[item.path];
            return (
              <Route
                key={item.path}
                path={item.path}
                element={
                  <RequirePermission anyOf={item.any}>
                    {Page ? <Page /> : <PlaceholderPage title={item.label} />}
                  </RequirePermission>
                }
              />
            );
          })}
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}