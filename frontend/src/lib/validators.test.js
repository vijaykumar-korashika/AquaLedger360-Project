import { describe, expect, it } from "vitest";
import { validate, validators } from "./validators";

describe("validators", () => {
  it("accepts only valid Indian mobile numbers", () => {
    expect(validators.phone("9876543210")).toBeNull();
    expect(validators.phone("1234567890")).not.toBeNull();
    expect(validators.phone("98765")).not.toBeNull();
    expect(validators.phone("")).toBeNull(); // optional unless also required
  });

  it("checks GSTIN format case-insensitively", () => {
    expect(validators.gstin("36ABCDE1234F1Z5")).toBeNull();
    expect(validators.gstin("36abcde1234f1z5")).toBeNull();
    expect(validators.gstin("BADGST")).not.toBeNull();
  });

  it("checks required, positive and non-negative numbers", () => {
    expect(validators.required("  ")).not.toBeNull();
    expect(validators.required("x")).toBeNull();
    expect(validators.positive("0")).not.toBeNull();
    expect(validators.positive("0.01")).toBeNull();
    expect(validators.nonNegative("-1")).not.toBeNull();
    expect(validators.nonNegative("0")).toBeNull();
  });
});

describe("validate", () => {
  const fields = [
    { name: "name", rules: [validators.required] },
    { name: "phone", rules: [validators.required, validators.phone] },
  ];

  it("reports the first failing rule per field", () => {
    const errors = validate(fields, { name: "", phone: "123" });
    expect(errors.name).toBe("This field is required.");
    expect(errors.phone).toBe("Enter a valid 10-digit mobile number.");
  });

  it("returns nothing for valid values", () => {
    expect(validate(fields, { name: "Ravi", phone: "9876543210" })).toEqual({});
  });
});