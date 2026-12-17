#!/usr/bin/env node
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  parseSubtitleSegments,
  renderSubtitle,
  type SubtitleFormat
} from "@opendub/core";
import { FasterWhisperAdapter, OpenAICompatibleTranslator } from "@opendub/models";
import { extractAudio } from "./media.js";

const FORMATS: readonly SubtitleFormat[] = ["srt", "vtt", "txt"];
const MODELS = ["tiny", "base", "small", "medium", "large-v3"] as const;
type ModelName = typeof MODELS[number];

function usage(): void {
  process.stdout.write(
    "OpenDub — English → Persian subtitle toolkit\n\n" +
    "Usage:\n" +
    "  opendub render <segments.json> --format <srt|vtt|txt> [--out <file>]\n" +
    "  opendub transcribe <media-file> [--model <tiny|base|small|medium|large-v3>] [--out <file>]\n" +
    "  opendub translate <transcript.json> --model <model-name> [--endpoint <url>] [--out <file>]\n" +
    "  opendub --help\n"
  );
}

function option(args: readonly string[], name: string): string | undefined {
  const index = args.indexOf(name);
  return index >= 0 ? args[index + 1] : undefined;
}

async function renderCommand(args: readonly string[]): Promise<void> {
  const inputPath = args[1];
  if (inputPath === undefined) throw new Error("Missing segments JSON file.");
  const formatValue = option(args, "--format");
  if (formatValue === undefined || !FORMATS.includes(formatValue as SubtitleFormat)) {
    throw new Error("Choose a supported format with --format srt|vtt|txt.");
  }
  const format = formatValue as SubtitleFormat;
  const outputPath = option(args, "--out") ??
    join(dirname(resolve(inputPath)), `${basename(inputPath, extname(inputPath))}.${format}`);
  const raw: unknown = JSON.parse(await readFile(inputPath, "utf8"));
  const segments = parseSubtitleSegments(raw);
  await writeFile(outputPath, renderSubtitle(segments, format), "utf8");
  process.stdout.write(`Wrote ${segments.length} segment(s) as ${format.toUpperCase()} to ${outputPath}\n`);
}

async function transcribeCommand(args: readonly string[]): Promise<void> {
  const inputPath = args[1];
  if (inputPath === undefined || inputPath.startsWith("--")) {
    throw new Error("Usage: opendub transcribe <media-file> [--model <name>] [--out <file>]");
  }
  const modelValue = option(args, "--model") ?? "base";
  if (!MODELS.includes(modelValue as ModelName)) {
    throw new Error(`Unsupported model: ${modelValue}`);
  }
  const model = modelValue as ModelName;
  const outputPath = resolve(option(args, "--out") ??
    join(dirname(resolve(inputPath)), `${basename(inputPath, extname(inputPath))}.en.json`));
  const ffmpegExecutable = option(args, "--ffmpeg") ?? "ffmpeg";
  const pythonExecutable = option(args, "--python") ?? "python3";
  const workerPath = fileURLToPath(new URL("../../../packages/models/python/worker.py", import.meta.url));
  const temporaryDirectory = await mkdtemp(join(tmpdir(), "opendub-"));
  const wavPath = join(temporaryDirectory, "audio.wav");

  try {
    process.stdout.write("Extracting audio with FFmpeg...\n");
    await extractAudio(resolve(inputPath), wavPath, ffmpegExecutable);
    process.stdout.write(`Transcribing locally with faster-whisper (${model})...\n`);
    const recognizer = new FasterWhisperAdapter({
      workerPath,
      model,
      device: "cpu",
      computeType: "int8",
      pythonExecutable
    });
    const result = await recognizer.transcribe({ mediaPath: wavPath });
    await writeFile(outputPath, `${JSON.stringify(result, null, 2)}\n`, "utf8");
    process.stdout.write(
      `Transcribed ${result.segments.length} segment(s) / ${result.duration.toFixed(1)} seconds.\n` +
      `English transcript saved to ${outputPath}\n`
    );
  } finally {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
}

async function translateCommand(args: readonly string[]): Promise<void> {
  const inputPath = args[1];
  if (inputPath === undefined || inputPath.startsWith("--")) {
    throw new Error("Usage: opendub translate <transcript.json> --model <model-name> [--endpoint <url>] [--out <file>]");
  }
  const model = option(args, "--model");
  if (model === undefined) throw new Error("Translation requires --model <model-name>.");
  const endpoint = option(args, "--endpoint") ?? "http://127.0.0.1:1234/v1";
  const outputPath = resolve(option(args, "--out") ??
    join(dirname(resolve(inputPath)), `${basename(inputPath, extname(inputPath))}.fa.srt`));
  const raw: unknown = JSON.parse(await readFile(inputPath, "utf8"));
  if (typeof raw !== "object" || raw === null || !("segments" in raw)) {
    throw new Error("Transcript JSON must contain a segments array.");
  }
  const segments = parseSubtitleSegments((raw as { segments: unknown }).segments);
  const translator = new OpenAICompatibleTranslator({
    endpoint,
    model,
    ...(process.env.OPENDUB_TRANSLATION_API_KEY === undefined
      ? {}
      : { apiKey: process.env.OPENDUB_TRANSLATION_API_KEY })
  });
  process.stdout.write(`Translating ${segments.length} segment(s) into Persian...\n`);
  const translated = await translator.translate(segments);
  await writeFile(outputPath, renderSubtitle(translated, "srt"), "utf8");
  process.stdout.write(`Persian SRT saved to ${outputPath}\n`);
}


async function dubCommand(args: readonly string[]): Promise<void> {
  const inputPath = args[1];
  if (inputPath === undefined || inputPath.startsWith("--")) {
    throw new Error("Usage: opendub dub <media-file> --translation-model <model-name> [--asr-model <name>] [--endpoint <url>] [--out <file>]");
  }
  const translationModel = option(args, "--translation-model");
  if (translationModel === undefined) throw new Error("The dub command requires --translation-model <model-name>.");
  const asrModel = option(args, "--asr-model") ?? "base";
  if (!MODELS.includes(asrModel as ModelName)) throw new Error(`Unsupported ASR model: ${asrModel}`);
  const endpoint = option(args, "--endpoint") ?? "http://127.0.0.1:1234/v1";
  const outputPath = resolve(option(args, "--out") ??
    join(dirname(resolve(inputPath)), `${basename(inputPath, extname(inputPath))}.fa.srt`));
  const temporaryDirectory = await mkdtemp(join(tmpdir(), "opendub-dub-"));
  const transcriptPath = join(temporaryDirectory, "transcript.en.json");
  try {
    process.stdout.write("Step 1/2: transcribing source media...\\n");
    await transcribeCommand(["transcribe", inputPath, "--model", asrModel, "--out", transcriptPath,
      "--ffmpeg", option(args, "--ffmpeg") ?? "ffmpeg", "--python", option(args, "--python") ?? "python3"]);
    process.stdout.write("Step 2/2: translating transcript into Persian...\\n");
    await translateCommand(["translate", transcriptPath, "--model", translationModel,
      "--endpoint", endpoint, "--out", outputPath]);
    process.stdout.write(`Complete: Persian subtitles saved to ${outputPath}\\n`);
  } finally {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
}

async function main(args: readonly string[]): Promise<void> {
  const [command] = args;
  if (command === "--help" || command === "-h" || command === undefined) {
    usage();
    return;
  }
  if (command === "render") return renderCommand(args);
  if (command === "transcribe") return transcribeCommand(args);
  if (command === "translate") return translateCommand(args);
  if (command === "dub") return dubCommand(args);
  usage();
  throw new Error(`Unknown command: ${command}`);
}

main(process.argv.slice(2)).catch((error: unknown) => {
  const message = error instanceof Error ? error.message : "Unexpected error";
  process.stderr.write(`opendub: ${message}\n`);
  process.exitCode = 1;
});
