#!/usr/bin/env node
import { readFile, writeFile } from "node:fs/promises";
import { basename, dirname, extname, join, resolve } from "node:path";
import {
  parseSubtitleSegments,
  renderSubtitle,
  type SubtitleFormat
} from "@opendub/core";

const FORMATS: readonly SubtitleFormat[] = ["srt", "vtt", "txt"];

function usage(): void {
  process.stdout.write(
    "OpenDub — English → Persian subtitle toolkit\n\n" +
    "Usage:\n" +
    "  opendub render <segments.json> --format <srt|vtt|txt> [--out <file>]\n" +
    "  opendub --help\n\n" +
    "The JSON input must be an array of { start, end, text } segments.\n"
  );
}

function option(args: readonly string[], name: string): string | undefined {
  const index = args.indexOf(name);
  return index >= 0 ? args[index + 1] : undefined;
}

async function main(args: readonly string[]): Promise<void> {
  const [command, inputPath] = args;

  if (command === "--help" || command === "-h" || command === undefined) {
    usage();
    return;
  }

  if (command !== "render" || inputPath === undefined) {
    usage();
    throw new Error("Unknown command or missing input file.");
  }

  const formatValue = option(args, "--format");
  if (formatValue === undefined || !FORMATS.includes(formatValue as SubtitleFormat)) {
    throw new Error("Choose a supported format with --format srt|vtt|txt.");
  }

  const format = formatValue as SubtitleFormat;
  const outputPath = option(args, "--out") ??
    join(dirname(resolve(inputPath)), `${basename(inputPath, extname(inputPath))}.${format}`);

  const raw: unknown = JSON.parse(await readFile(inputPath, "utf8"));
  const segments = parseSubtitleSegments(raw);
  const output = renderSubtitle(segments, format);
  await writeFile(outputPath, output, "utf8");

  process.stdout.write(
    `Wrote ${segments.length} segment(s) as ${format.toUpperCase()} to ${outputPath}\n`
  );
}

main(process.argv.slice(2)).catch((error: unknown) => {
  const message = error instanceof Error ? error.message : "Unexpected error";
  process.stderr.write(`opendub: ${message}\n`);
  process.exitCode = 1;
});
