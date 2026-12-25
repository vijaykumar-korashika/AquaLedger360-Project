import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { Spinner } from "../components/ui";
import ForbiddenPage from "../pages/ForbiddenPage";
import ForcedPasswordChange from "../pages/ForcedPasswordChange";

export function ProtectedRoute() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  // A temporary password must be replaced before anything else is shown.
  if (user.must_change_password) return <ForcedPasswordChange />;
  return <Outlet />;
}

export function RequirePermission({ anyOf, children }) {
  const { canAny } = useAuth();
  return canAny(anyOf) ? children : <ForbiddenPage />;
}