import { describe, expect, it } from "vitest";
import { fieldErrorsFrom } from "./forms";

const fail = (data) => ({ response: { data } });

describe("fieldErrorsFrom", () => {
  it("maps field errors and joins several messages", () => {
    const { errors, general } = fieldErrorsFrom(
      fail({ phone: ["A farmer with this phone already exists."], name: ["Too short.", "Invalid."] }),
    );
    expect(errors.phone).toBe("A farmer with this phone already exists.");
    expect(errors.name).toBe("Too short. Invalid.");
    expect(general).toBe("");
  });

  it("puts non-field errors in the general message", () => {
    const { errors, general } = fieldErrorsFrom(fail({ non_field_errors: ["Must make a unique set."] }));
    expect(errors).toEqual({});
    expect(general).toBe("Must make a unique set.");
  });

  it("uses detail as the general message", () => {
    expect(fieldErrorsFrom(fail({ detail: "Not allowed." })).general).toBe("Not allowed.");
  });

  it("handles network failures", () => {
    expect(fieldErrorsFrom({ message: "Network Error" }).general).toBe("Network Error");
  });
});