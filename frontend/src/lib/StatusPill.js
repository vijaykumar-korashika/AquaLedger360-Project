import { statusTone } from "../lib/status";
import { titleCase } from "../lib/format";
import { Badge } from "./ui";

export default function StatusPill({ status }) {
  return <Badge tone={statusTone(status)}>{titleCase(status)}</Badge>;
}