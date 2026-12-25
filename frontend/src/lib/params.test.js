import { describe, expect, it } from "vitest";
import { cleanParams } from "./params";

describe("cleanParams", () => {
  it("drops empty values but keeps zero and false", () => {
    expect(cleanParams({ page: 1, search: "", is_active: "", flag: false, n: 0, x: null, y: undefined }))
      .toEqual({ page: 1, flag: false, n: 0 });
  });
});