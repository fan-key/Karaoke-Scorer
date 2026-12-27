import { expect, test } from "vitest";
import { lineAt } from "./lyrics";

test("the current line is the last one that has started", () => {
  const lines = [{ time: 5, text: "a" }, { time: 8, text: "b" }];
  expect([0, 5, 7.9, 8, 99].map((t) => lineAt(lines, t))).toEqual([-1, 0, 0, 1, 1]);
  expect(lineAt([], 3)).toBe(-1);
});
