import { describe, expect, it } from "vitest";
import { validators } from "./validators";

describe("validators.email", () => {
  it("accepts normal addresses and rejects malformed ones", () => {
    expect(validators.email("owner@aqualedger.com")).toBeNull();
    expect(validators.email(" owner@aqualedger.com ")).toBeNull();
    expect(validators.email("owner@")).not.toBeNull();
    expect(validators.email("no-at-sign")).not.toBeNull();
    expect(validators.email("")).not.toBeNull();
  });
});