import { useAuth } from "../auth/AuthContext";
import ChangePasswordForm from "../components/ChangePasswordForm";

export default function ForcedPasswordChange() {
  const { user, logout } = useAuth();
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-sky-50 to-slate-100 p-4">
      <div className="w-full max-w-md space-y-5 rounded-2xl bg-white p-8 shadow-lg">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Set a new password</h1>
          <p className="mt-1 text-sm text-slate-500">
            Hello {user.full_name}. Your account is using a temporary password. Choose your own to continue.
          </p>
        </div>
        <ChangePasswordForm />
        <button onClick={logout} className="text-sm text-slate-500 hover:underline">Sign out</button>
      </div>
    </div>
  );
}