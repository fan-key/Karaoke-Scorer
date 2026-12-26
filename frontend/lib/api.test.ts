import { afterEach, expect, test, vi } from "vitest";
import { getSong, isFinished, statusLabel, uploadSong, type Status } from "./api";

afterEach(() => vi.unstubAllGlobals());

const respond = (status: number, body: string) => {
  const fetch = vi.fn(async (url: string) => new Response(url && body, { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
};

test("shows the server's explanation when a request is refused", async () => {
  respond(404, '{"detail":"That song does not exist."}');
  await expect(getSong("x")).rejects.toThrow("That song does not exist.");
});

test("shows a readable message when the error is not JSON", async () => {
  respond(500, "Internal Server Error");
  await expect(getSong("x")).rejects.toThrow("The karaoke server had a problem. Please try again.");
});

test("explains when the server cannot be reached", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  await expect(getSong("x")).rejects.toThrow("Can't reach the karaoke server. Is it running?");
});

test("keeps special characters in an uploaded filename", async () => {
  const fetch = respond(200, "{}");
  await uploadSong(new File(["x"], "a & b #1 夜.mp3"));
  const url = new URL(fetch.mock.calls[0][0]);
  expect(url.searchParams.get("filename")).toBe("a & b #1 夜.mp3");
});

test("only ready and failed songs are finished, and every status has its own label", () => {
  const statuses: Status[] = [
    "PENDING", "DOWNLOADING", "SEPARATING_VOCALS", "EXTRACTING_PITCH", "VALIDATING", "READY", "FAILED",
  ];
  expect(statuses.filter(isFinished)).toEqual(["READY", "FAILED"]);
  const labels = statuses.map(statusLabel);
  expect(labels.every(Boolean)).toBe(true);
  expect(new Set(labels).size).toBe(7);
});
