import { describe, expect, it } from "vitest";
import { makeChecker } from "./permissions";

describe("makeChecker", () => {
  const { can, canAny } = makeChecker(["sales.view", "inventory.view"]);

  it("checks a single permission", () => {
    expect(can("sales.view")).toBe(true);
    expect(can("finance.view")).toBe(false);
  });

  it("passes canAny when any code matches", () => {
    expect(canAny(["finance.view", "sales.view"])).toBe(true);
    expect(canAny(["finance.view", "audit.view"])).toBe(false);
  });

  it("treats no requirement as open to everyone", () => {
    expect(canAny(null)).toBe(true);
    expect(canAny([])).toBe(true);
  });

  it("denies everything to a user with no permissions", () => {
    const nobody = makeChecker([]);
    expect(nobody.can("sales.view")).toBe(false);
  });
});