import { describe, expect, it } from "vitest";
import { passwordChecks, validatePasswordChange } from "./passwords";

describe("passwordChecks", () => {
  it("ticks each rule as the password improves", () => {
    const ok = (next, current = "old-pass") =>
      Object.fromEntries(passwordChecks({ current, next }).map((c) => [c.id, c.ok]));
    expect(ok("abc")).toEqual({ length: false, numeric: true, different: true });
    expect(ok("12345678")).toEqual({ length: true, numeric: false, different: true });
    expect(ok("old-pass")).toMatchObject({ different: false });
    expect(ok("Strong#Pass1")).toEqual({ length: true, numeric: true, different: true });
  });
});

describe("validatePasswordChange", () => {
  const good = { current: "old-pass", next: "Strong#Pass1", confirm: "Strong#Pass1" };

  it("accepts a valid change", () => {
    expect(validatePasswordChange(good)).toEqual({});
  });
  it("needs the current password", () => {
    expect(validatePasswordChange({ ...good, current: "" }).current).toBeTruthy();
  });
  it("rejects short, all-digit and unchanged passwords", () => {
    expect(validatePasswordChange({ ...good, next: "abc", confirm: "abc" }).next).toMatch(/at least 8/i);
    expect(validatePasswordChange({ ...good, next: "12345678", confirm: "12345678" }).next).toMatch(/only digits/i);
    expect(validatePasswordChange({ ...good, next: "old-pass1", confirm: "old-pass1", current: "old-pass1" }).next)
      .toMatch(/different/i);
  });
  it("rejects a mismatched confirmation", () => {
    expect(validatePasswordChange({ ...good, confirm: "Other#Pass1" }).confirm).toMatch(/do not match/i);
  });
});