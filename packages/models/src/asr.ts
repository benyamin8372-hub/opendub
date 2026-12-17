import { spawn } from "node:child_process";
import { z } from "zod";

export const transcriptionSegmentSchema = z.object({
  start: z.number().finite().nonnegative(),
  end: z.number().finite().positive(),
  text: z.string().trim().min(1)
}).strict().refine((segment) => segment.end >= segment.start, {
  message: "Segment end must not precede its start",
  path: ["end"]
});

export const transcriptionResultSchema = z.object({
  language: z.literal("en"),
  duration: z.number().finite().nonnegative(),
  model: z.string().min(1),
  segments: z.array(transcriptionSegmentSchema)
}).strict();

export const transcribeInputSchema = z.object({
  mediaPath: z.string().trim().min(1)
}).strict();

export const fasterWhisperOptionsSchema = z.object({
  model: z.enum(["tiny", "base", "small", "medium", "large-v3"]).default("base"),
  device: z.enum(["cpu", "cuda"]).default("cpu"),
  computeType: z.enum(["int8", "float16", "float32"]).default("int8"),
  pythonExecutable: z.string().min(1).default("python3"),
  workerPath: z.string().min(1)
}).strict();

export type TranscriptionSegment = z.infer<typeof transcriptionSegmentSchema>;
export type TranscriptionResult = z.infer<typeof transcriptionResultSchema>;
export type TranscribeInput = z.infer<typeof transcribeInputSchema>;
export type FasterWhisperOptions = z.input<typeof fasterWhisperOptionsSchema>;

export interface SpeechRecognizer {
  transcribe(input: TranscribeInput): Promise<TranscriptionResult>;
}

export type WorkerRunner = (
  executable: string,
  args: readonly string[]
) => Promise<string>;

function runWorker(executable: string, args: readonly string[]): Promise<string> {
  return new Promise((resolve, reject) => {
    const child = spawn(executable, [...args], { stdio: ["ignore", "pipe", "pipe"] });
    const stdout: Buffer[] = [];
    const stderr: Buffer[] = [];

    child.stdout.on("data", (chunk: Buffer) => stdout.push(chunk));
    child.stderr.on("data", (chunk: Buffer) => stderr.push(chunk));
    child.once("error", reject);
    child.once("close", (code) => {
      if (code !== 0) {
        const detail = Buffer.concat(stderr).toString("utf8").trim();
        reject(new Error(detail || `ASR worker exited with code ${String(code)}`));
        return;
      }
      resolve(Buffer.concat(stdout).toString("utf8"));
    });
  });
}

export class FasterWhisperAdapter implements SpeechRecognizer {
  private readonly options: z.infer<typeof fasterWhisperOptionsSchema>;
  private readonly runner: WorkerRunner;

  constructor(options: FasterWhisperOptions, runner: WorkerRunner = runWorker) {
    this.options = fasterWhisperOptionsSchema.parse(options);
    this.runner = runner;
  }

  async transcribe(input: TranscribeInput): Promise<TranscriptionResult> {
    const validatedInput = transcribeInputSchema.parse(input);
    const args = [
      this.options.workerPath,
      validatedInput.mediaPath,
      "--model", this.options.model,
      "--device", this.options.device,
      "--compute-type", this.options.computeType
    ];
    const output = await this.runner(this.options.pythonExecutable, args);
    const parsed: unknown = JSON.parse(output);
    return transcriptionResultSchema.parse(parsed);
  }
}
