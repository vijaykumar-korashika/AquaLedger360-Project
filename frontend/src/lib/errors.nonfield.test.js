import { describe, expect, it } from "vitest";
import { getErrorMessage } from "./errors";

describe("getErrorMessage with non-field errors", () => {
  it("shows the message without a technical prefix", () => {
    const error = { response: { data: { non_field_errors: ["This is the last active Owner."] } } };
    expect(getErrorMessage(error)).toBe("This is the last active Owner.");
  });
});