import { describe, expect, it } from "vitest";
import { ROLE_OPTIONS, roleLabel } from "./roles";

describe("roles", () => {
  it("labels every role the backend has", () => {
    expect(ROLE_OPTIONS).toHaveLength(9);
    expect(roleLabel("warehouse_manager")).toBe("Warehouse manager");
  });
  it("falls back to a readable name for an unknown role", () => {
    expect(roleLabel("night_watchman")).toBe("night watchman");
  });
});