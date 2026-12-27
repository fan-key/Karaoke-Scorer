import { expect, test } from "vitest";
import { micError } from "./mic";

test("each microphone problem gets its own plain explanation", () => {
  const messages = ["NotAllowedError", "NotFoundError", "NotReadableError", "SomethingElse"].map((name) =>
    micError(new DOMException("technical detail", name)),
  );
  expect(new Set(messages).size).toBe(4);
  expect(messages.join()).not.toContain("technical detail");
  expect(messages[0]).toMatch(/allow/i);
});
