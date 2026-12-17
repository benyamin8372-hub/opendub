import {
  subtitleSegmentsSchema,
  type SubtitleFormat,
  type SubtitleSegment
} from "./types.js";

function timestamp(seconds: number, separator: "," | "."): string {
  const milliseconds = Math.round(seconds * 1000);
  const hours = Math.floor(milliseconds / 3_600_000);
  const minutes = Math.floor((milliseconds % 3_600_000) / 60_000);
  const wholeSeconds = Math.floor((milliseconds % 60_000) / 1000);
  const remainder = milliseconds % 1000;

  return [
    String(hours).padStart(2, "0"),
    String(minutes).padStart(2, "0"),
    String(wholeSeconds).padStart(2, "0")
  ].join(":") + separator + String(remainder).padStart(3, "0");
}

export function parseSubtitleSegments(input: unknown): SubtitleSegment[] {
  return subtitleSegmentsSchema.parse(input);
}

export function renderSrt(segments: readonly SubtitleSegment[]): string {
  const validated = parseSubtitleSegments(segments);

  return validated.map((segment, index) => [
    String(index + 1),
    `${timestamp(segment.start, ",")} --> ${timestamp(segment.end, ",")}`,
    segment.text
  ].join("\n")).join("\n\n") + (validated.length > 0 ? "\n" : "");
}

export function renderVtt(segments: readonly SubtitleSegment[]): string {
  const validated = parseSubtitleSegments(segments);

  const cues = validated.map((segment) => [
    `${timestamp(segment.start, ".")} --> ${timestamp(segment.end, ".")}`,
    segment.text
  ].join("\n"));

  return ["WEBVTT", "", ...cues].join("\n") + (cues.length > 0 ? "\n" : "");
}

export function renderTranscript(segments: readonly SubtitleSegment[]): string {
  return parseSubtitleSegments(segments)
    .map((segment) => segment.text)
    .join("\n");
}

export function renderSubtitle(
  segments: readonly SubtitleSegment[],
  format: SubtitleFormat
): string {
  switch (format) {
    case "srt":
      return renderSrt(segments);
    case "vtt":
      return renderVtt(segments);
    case "txt":
      return renderTranscript(segments);
  }
}
