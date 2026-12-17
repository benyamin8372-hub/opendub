import { z } from "zod";

export const subtitleSegmentSchema = z.object({
  start: z.number().finite().nonnegative(),
  end: z.number().finite().positive(),
  text: z.string().trim().min(1)
}).refine((segment) => segment.end >= segment.start, {
  message: "Segment end must be greater than or equal to start",
  path: ["end"]
});

export const subtitleSegmentsSchema = z.array(subtitleSegmentSchema);

export type SubtitleSegment = z.infer<typeof subtitleSegmentSchema>;
export type SubtitleFormat = "srt" | "vtt" | "txt";
