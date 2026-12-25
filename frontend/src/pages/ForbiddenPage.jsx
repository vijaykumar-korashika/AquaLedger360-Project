// src/pages/ForbiddenPage.jsx
import { Link } from "react-router-dom";

export default function ForbiddenPage() {
  return (
    <div className="py-16 text-center">
      <p className="text-5xl font-bold text-slate-300">403</p>
      <p className="mt-2 text-slate-600">Your role does not have access to this page.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-sky-600 hover:underline">Back to the dashboard</Link>
    </div>
  );
}