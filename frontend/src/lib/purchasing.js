export const emptyRow = () => ({ grade: "", quantity_kg: "", rate_per_kg: "" });

// Estimated line amount (the server's figure is final). Null while the line is incomplete.
export function lineAmount(row, defaultRate) {
  const quantity = Number(row.quantity_kg);
  const rate = row.rate_per_kg !== "" ? Number(row.rate_per_kg) : Number(defaultRate ?? NaN);
  if (!(quantity > 0) || !(rate > 0)) return null;
  return Math.round(quantity * rate * 100) / 100;
}

export function estimateTotal(rows, rateByGrade) {
  let total = 0;
  let complete = true;
  for (const row of rows) {
    const amount = lineAmount(row, rateByGrade[row.grade]);
    if (amount === null) {
      if (row.grade || row.quantity_kg) complete = false; // a started line with no usable rate
      continue;
    }
    total += amount;
  }
  return { total: Math.round(total * 100) / 100, complete };
}

// Returns { rowIndex: { field: message } }.
export function validateOrderRows(rows) {
  const errors = {};
  const seen = new Set();
  rows.forEach((row, index) => {
    const problems = {};
    if (!row.grade) problems.grade = "Choose a count.";
    else if (seen.has(row.grade)) problems.grade = "Already added.";
    else seen.add(row.grade);
    if (!(Number(row.quantity_kg) > 0)) problems.quantity_kg = "Enter a quantity.";
    if (row.rate_per_kg !== "" && !(Number(row.rate_per_kg) > 0)) problems.rate_per_kg = "Must be above zero.";
    if (Object.keys(problems).length) errors[index] = problems;
  });
  return errors;
}

export function toOrderPayload({ farmer, purchase_date, notes }, rows) {
  return {
    farmer,
    purchase_date,
    notes,
    items: rows.map((row) => ({
      grade: row.grade,
      quantity_kg: row.quantity_kg,
      ...(row.rate_per_kg !== "" ? { rate_per_kg: row.rate_per_kg } : {}), // blank = today's rate
    })),
  };
}