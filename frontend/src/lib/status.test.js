import { describe, expect, it } from "vitest";
import { statusTone } from "./status";

describe("statusTone", () => {
  it("gives every workflow state a sensible colour", () => {
    expect(statusTone("approved")).toBe("green");
    expect(statusTone("pending_approval")).toBe("amber");
    expect(statusTone("rejected")).toBe("red");
    expect(statusTone("dispatched")).toBe("sky");
  });
  it("falls back to neutral for unknown states", () => {
    expect(statusTone("something_new")).toBe("slate");
  });
});