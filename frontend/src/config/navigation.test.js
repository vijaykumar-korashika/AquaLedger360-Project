import { describe, expect, it } from "vitest";
import { makeChecker } from "../auth/permissions";
import { NAV_ITEMS, visibleNav } from "./navigation";

const labels = (permissions) =>
  visibleNav(NAV_ITEMS, makeChecker(permissions).canAny).map((i) => i.label);

describe("visibleNav", () => {
  it("shows a sales manager only what their role allows", () => {
    const menu = labels(["sales.view", "sales.create", "inventory.view", "delivery.view",
      "customer.view", "catalog.view", "rate.sell.view"]);
    expect(menu).toEqual(expect.arrayContaining(["Dashboard", "Sales orders", "Stock", "Dispatch", "Customers", "Rates"]));
    ["Payments", "Dues", "Reports", "Audit log", "Users", "Purchase orders", "Expenses"].forEach((hidden) =>
      expect(menu).not.toContain(hidden));
  });

  it("gives delivery staff dispatch but no sales prices or finance", () => {
    const menu = labels(["delivery.view", "delivery.manage", "customer.view", "catalog.view"]);
    expect(menu).toContain("Dispatch");
    expect(menu).not.toContain("Sales orders");
    expect(menu).not.toContain("Payments");
  });

  it("always shows the dashboard and notifications", () => {
    expect(labels([])).toEqual(["Dashboard", "Notifications"]);
  });

  it("gives every item a unique path", () => {
    const paths = NAV_ITEMS.map((i) => i.path);
    expect(new Set(paths).size).toBe(paths.length);
  });
});