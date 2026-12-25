import { describe, expect, it } from "vitest";
import { emptyRow, estimateTotal, lineAmount, toOrderPayload, validateOrderRows } from "./purchasing";

describe("lineAmount", () => {
  it("multiplies quantity by an explicit rate", () => {
    expect(lineAmount({ quantity_kg: "100", rate_per_kg: "310" }, "300")).toBe(31000);
  });
  it("falls back to today's rate when the rate is blank", () => {
    expect(lineAmount({ quantity_kg: "100", rate_per_kg: "" }, "300")).toBe(30000);
  });
  it("rounds to two places like the server", () => {
    expect(lineAmount({ quantity_kg: "33.33", rate_per_kg: "7.77" })).toBe(258.97);
  });
  it("is null while a line is incomplete", () => {
    expect(lineAmount({ quantity_kg: "", rate_per_kg: "300" })).toBeNull();
    expect(lineAmount({ quantity_kg: "10", rate_per_kg: "" }, undefined)).toBeNull();
  });
});

describe("estimateTotal", () => {
  it("adds up complete lines and ignores untouched ones", () => {
    const rows = [{ grade: "a", quantity_kg: "10", rate_per_kg: "300" }, emptyRow()];
    expect(estimateTotal(rows, {})).toEqual({ total: 3000, complete: true });
  });
  it("flags a started line that has no usable rate", () => {
    const rows = [{ grade: "a", quantity_kg: "10", rate_per_kg: "" }];
    expect(estimateTotal(rows, {})).toEqual({ total: 0, complete: false });
  });
});

describe("validateOrderRows", () => {
  it("reports missing count, quantity and a bad rate", () => {
    const errors = validateOrderRows([{ grade: "", quantity_kg: "0", rate_per_kg: "-5" }]);
    expect(errors[0]).toEqual({
      grade: "Choose a count.", quantity_kg: "Enter a quantity.", rate_per_kg: "Must be above zero.",
    });
  });
  it("catches a repeated count and passes clean rows", () => {
    const rows = [
      { grade: "a", quantity_kg: "5", rate_per_kg: "" },
      { grade: "a", quantity_kg: "5", rate_per_kg: "" },
    ];
    expect(validateOrderRows(rows)[1].grade).toBe("Already added.");
    expect(validateOrderRows([rows[0]])).toEqual({});
  });
});

describe("toOrderPayload", () => {
  it("omits blank rates so the server applies today's rate", () => {
    const payload = toOrderPayload(
      { farmer: "f1", purchase_date: "2026-12-23", notes: "" },
      [{ grade: "a", quantity_kg: "10", rate_per_kg: "" }, { grade: "b", quantity_kg: "5", rate_per_kg: "320" }],
    );
    expect(payload.items[0]).toEqual({ grade: "a", quantity_kg: "10" });
    expect(payload.items[1].rate_per_kg).toBe("320");
  });
});