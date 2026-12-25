const round2 = (n) => Math.round(n * 100) / 100;

// Ordered, received so far and outstanding kg per grade (cancelled receipts do not count).
export function receivingSummary(order, receipts) {
  const received = {};
  for (const receipt of receipts) {
    if (receipt.status !== "posted") continue;
    for (const item of receipt.items) {
      received[item.grade] = (received[item.grade] ?? 0) + Number(item.received_kg);
    }
  }
  return order.items.map((item) => {
    const ordered = Number(item.quantity_kg);
    const so_far = received[item.grade] ?? 0;
    return {
      grade: item.grade,
      grade_count: item.grade_count,
      ordered,
      received: round2(so_far),
      outstanding: round2(Math.max(0, ordered - so_far)),
    };
  });
}

export function validateReceiptRows(rows) {
  const errors = {};
  let anything = false;
  rows.forEach((row, index) => {
    const received = row.received_kg === "" ? 0 : Number(row.received_kg);
    const rejected = row.rejected_kg === "" ? 0 : Number(row.rejected_kg);
    const problems = {};
    if (Number.isNaN(received) || received < 0) problems.received_kg = "Cannot be negative.";
    if (Number.isNaN(rejected) || rejected < 0) problems.rejected_kg = "Cannot be negative.";
    if (!problems.received_kg && !problems.rejected_kg && rejected > received) {
      problems.rejected_kg = "Cannot exceed the quantity received.";
    }
    if (received > 0) anything = true;
    if (Object.keys(problems).length) errors[index] = problems;
  });
  return { errors, anything };
}

// Only lines with something received are sent.
export function toReceiptItems(rows) {
  return rows
    .filter((row) => Number(row.received_kg) > 0)
    .map((row) => ({
      grade: row.grade,
      received_kg: row.received_kg,
      rejected_kg: row.rejected_kg === "" ? "0" : row.rejected_kg,
    }));
}