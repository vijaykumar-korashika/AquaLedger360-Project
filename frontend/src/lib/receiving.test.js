import { describe, expect, it } from "vitest";
import { receivingSummary, toReceiptItems, validateReceiptRows } from "./receiving";

const order = { items: [{ grade: "g30", grade_count: 30, quantity_kg: "100.00" }] };
const receipt = (status, kg) => ({ status, items: [{ grade: "g30", received_kg: kg }] });

describe("receivingSummary", () => {
  it("shows what is outstanding after partial receipts", () => {
    const [row] = receivingSummary(order, [receipt("posted", "60.00")]);
    expect(row).toMatchObject({ ordered: 100, received: 60, outstanding: 40 });
  });
  it("ignores cancelled receipts and never goes below zero", () => {
    expect(receivingSummary(order, [receipt("cancelled", "60.00")])[0].outstanding).toBe(100);
    expect(receivingSummary(order, [receipt("posted", "105.00")])[0].outstanding).toBe(0);
  });
});

describe("validateReceiptRows", () => {
  it("rejects more rejected than received, and negatives", () => {
    const { errors } = validateReceiptRows([
      { received_kg: "10", rejected_kg: "11" },
      { received_kg: "-1", rejected_kg: "" },
    ]);
    expect(errors[0].rejected_kg).toBe("Cannot exceed the quantity received.");
    expect(errors[1].received_kg).toBe("Cannot be negative.");
  });
  it("reports whether anything is being received", () => {
    expect(validateReceiptRows([{ received_kg: "", rejected_kg: "" }]).anything).toBe(false);
    expect(validateReceiptRows([{ received_kg: "5", rejected_kg: "" }]).anything).toBe(true);
  });
});

describe("toReceiptItems", () => {
  it("sends only lines with something received and defaults rejected to zero", () => {
    const items = toReceiptItems([
      { grade: "a", received_kg: "10", rejected_kg: "" },
      { grade: "b", received_kg: "", rejected_kg: "" },
    ]);
    expect(items).toEqual([{ grade: "a", received_kg: "10", rejected_kg: "0" }]);
  });
});