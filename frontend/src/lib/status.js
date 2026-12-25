export const STATUS_TONES = {
  draft: "slate",
  pending: "amber",
  pending_approval: "amber",
  approved: "green",
  posted: "green",
  confirmed: "sky",
  packed: "sky",
  dispatched: "sky",
  delivered: "green",
  rejected: "red",
  reversed: "red",
  cancelled: "slate",
};

export const statusTone = (status) => STATUS_TONES[status] ?? "slate";