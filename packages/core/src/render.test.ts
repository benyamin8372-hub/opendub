import { describe, expect, it } from "vitest";
import {
  parseSubtitleSegments,
  renderSrt,
  renderTranscript,
  renderVtt
} from "./index.js";

const sample = [
  { start: 1.25, end: 3.5, text: "سلام، دنیا!" },
  { start: 4, end: 5.125, text: "این یک آزمایش است." }
];

describe("subtitle rendering", () => {
  it("renders correctly indexed SRT cues with millisecond timestamps", () => {
    expect(renderSrt(sample)).toBe(
      "1\n00:00:01,250 --> 00:00:03,500\nسلام، دنیا!\n\n" +
      "2\n00:00:04,000 --> 00:00:05,125\nاین یک آزمایش است.\n"
    );
  });

  it("renders WebVTT with the required header", () => {
    expect(renderVtt(sample)).toBe(
      "WEBVTT\n\n00:00:01.250 --> 00:00:03.500\nسلام، دنیا!\n\n" +
      "00:00:04.000 --> 00:00:05.125\nاین یک آزمایش است.\n"
    );
  });

  it("renders a plain transcript without timestamps", () => {
    expect(renderTranscript(sample)).toBe("سلام، دنیا!\nاین یک آزمایش است.");
  });

  it("accepts an empty transcript", () => {
    expect(renderSrt([])).toBe("");
    expect(renderVtt([])).toBe("WEBVTT\n");
    expect(renderTranscript([])).toBe("");
  });

  it("rejects malformed or empty segments at the boundary", () => {
    expect(() => parseSubtitleSegments([{ start: -1, end: 2, text: "bad" }])).toThrow();
    expect(() => parseSubtitleSegments([{ start: 3, end: 2, text: "bad" }])).toThrow();
    expect(() => parseSubtitleSegments([{ start: 1, end: 2, text: "  " }])).toThrow();
  });

  it("rounds fractional milliseconds safely", () => {
    expect(renderSrt([{ start: 0.0006, end: 1.9996, text: "x" }]))
      .toContain("00:00:00,001 --> 00:00:02,000");
  });
});
