import { describe, expect, it } from "vitest";
import { getErrorMessage } from "./errors";

const withData = (data) => ({ response: { data } });

describe("getErrorMessage", () => {
  it("uses the detail message from the API", () => {
    expect(getErrorMessage(withData({ detail: "Only draft orders can be edited." }))).toBe(
      "Only draft orders can be edited.");
  });

  it("joins field errors", () => {
    expect(getErrorMessage(withData({ phone: ["Enter a valid number."], name: ["Required."] }))).toBe(
      "phone: Enter a valid number. | name: Required.");
  });

  it("falls back to the network error message", () => {
    expect(getErrorMessage({ message: "Network Error" })).toBe("Network Error");
  });
});