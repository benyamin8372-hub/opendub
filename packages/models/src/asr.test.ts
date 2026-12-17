import { describe, expect, it } from "vitest";
import {
  FasterWhisperAdapter,
  transcriptionResultSchema,
  type WorkerRunner
} from "./asr.js";

const validOutput = JSON.stringify({
  language: "en",
  duration: 3.2,
  model: "base",
  segments: [
    { start: 0.2, end: 1.4, text: "Hello there." },
    { start: 1.5, end: 3.0, text: "Welcome to OpenDub." }
  ]
});

describe("FasterWhisperAdapter", () => {
  it("passes local media and model options to the worker", async () => {
    let capturedArgs: readonly string[] = [];
    const runner: WorkerRunner = async (_executable, args) => {
      capturedArgs = args;
      return validOutput;
    };
    const adapter = new FasterWhisperAdapter({
      workerPath: "worker.py",
      model: "base",
      device: "cpu",
      computeType: "int8"
    }, runner);

    const result = await adapter.transcribe({ mediaPath: "./sample.wav" });

    expect(capturedArgs).toEqual([
      "worker.py", "./sample.wav", "--model", "base",
      "--device", "cpu", "--compute-type", "int8"
    ]);
    expect(result.language).toBe("en");
    expect(result.segments).toHaveLength(2);
  });

  it("rejects malformed worker output", async () => {
    const runner: WorkerRunner = async () => JSON.stringify({
      language: "fa",
      duration: 2,
      model: "base",
      segments: []
    });
    const adapter = new FasterWhisperAdapter({ workerPath: "worker.py" }, runner);

    await expect(adapter.transcribe({ mediaPath: "./sample.wav" })).rejects.toThrow();
  });

  it("rejects invalid segment timestamps", () => {
    expect(() => transcriptionResultSchema.parse({
      language: "en",
      duration: 2,
      model: "base",
      segments: [{ start: 2, end: 1, text: "Invalid timing" }]
    })).toThrow();
  });

  it("rejects blank media paths before starting the worker", async () => {
    const runner: WorkerRunner = async () => {
      throw new Error("Runner should not be called");
    };
    const adapter = new FasterWhisperAdapter({ workerPath: "worker.py" }, runner);

    await expect(adapter.transcribe({ mediaPath: " " })).rejects.toThrow();
  });
});
