// src/pages/PlaceholderPage.jsx
import { Card } from "../components/ui";

export default function PlaceholderPage({ title }) {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{title}</h1>
      <Card>
        <p className="text-sm text-slate-500">
          This screen is built in a later step. The menu, route and permission rules are already in place.
        </p>
      </Card>
    </div>
  );
}

