import { describe, expect, it } from "vitest";
import { itemErrorsFrom } from "./forms";

const fail = (data) => ({ response: { data } });

describe("itemErrorsFrom", () => {
  it("maps errors to the line they belong to", () => {
    const { rows, messages } = itemErrorsFrom(fail({ items: [{}, { quantity_kg: ["Enter a number."] }] }));
    expect(rows).toEqual({ 1: { quantity_kg: "Enter a number." } });
    expect(messages).toEqual([]);
  });
  it("keeps list-level messages", () => {
    expect(itemErrorsFrom(fail({ items: ["Each grade can appear only once per order."] })).messages)
      .toEqual(["Each grade can appear only once per order."]);
  });
  it("is empty when there are no item errors", () => {
    expect(itemErrorsFrom(fail({ farmer: ["Required."] }))).toEqual({ rows: {}, messages: [] });
  });
});