import { spawn } from "node:child_process";

export function buildFfmpegArgs(inputPath: string, outputPath: string): string[] {
  return [
    "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
    "-i", inputPath,
    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
    outputPath
  ];
}

export function runProcess(
  executable: string,
  args: readonly string[],
  label: string
): Promise<void> {
  return new Promise((resolve, reject) => {
    const child = spawn(executable, [...args], { stdio: ["ignore", "ignore", "pipe"] });
    const stderr: Buffer[] = [];
    child.stderr.on("data", (chunk: Buffer) => stderr.push(chunk));
    child.once("error", (error) => reject(new Error(`Could not start ${label}: ${error.message}`)));
    child.once("close", (code) => {
      if (code === 0) {
        resolve();
        return;
      }
      const detail = Buffer.concat(stderr).toString("utf8").trim();
      reject(new Error(detail || `${label} exited with code ${String(code)}`));
    });
  });
}

export async function extractAudio(
  inputPath: string,
  outputPath: string,
  ffmpegExecutable = "ffmpeg"
): Promise<void> {
  await runProcess(ffmpegExecutable, buildFfmpegArgs(inputPath, outputPath), "FFmpeg");
}
