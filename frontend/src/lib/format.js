const inr2 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
export const formatRate = (value) => inr2.format(Number(value ?? 0));


const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export const formatINR = (value) => inr.format(Number(value ?? 0));
export const formatKg = (value) =>
  `${Number(value ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })} kg`;
export const isoDate = (date) => date.toLocaleDateString("en-CA"); // YYYY-MM-DD, local time
export const daysAgo = (n) => {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d;
};
export const titleCase = (text) =>
  text.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase());


export const formatMoney = formatRate; // amounts keep their paise
export const formatDate = (iso) =>
  iso
    ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })
    : "-";
export const formatDateTime = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })
    : "-";