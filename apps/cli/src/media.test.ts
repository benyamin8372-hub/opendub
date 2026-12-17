import { describe, expect, it } from "vitest";
import { buildFfmpegArgs } from "./media.js";

describe("buildFfmpegArgs", () => {
  it("extracts mono 16 kHz PCM WAV without invoking a shell", () => {
    expect(buildFfmpegArgs("input video.mp4", "/tmp/audio.wav")).toEqual([
      "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
      "-i", "input video.mp4", "-vn", "-ac", "1", "-ar", "16000",
      "-c:a", "pcm_s16le", "/tmp/audio.wav"
    ]);
  });
});
