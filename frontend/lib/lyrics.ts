import type { LyricLine } from "./api";

/** Index of the line being sung at time t, or -1 before the first. */
export const lineAt = (lines: LyricLine[], t: number) => lines.findLastIndex((line) => line.time <= t);
