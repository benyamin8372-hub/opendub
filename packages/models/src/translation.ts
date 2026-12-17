import { z } from "zod";

export const translationSegmentSchema = z.object({
  start: z.number().finite().nonnegative(),
  end: z.number().finite().positive(),
  text: z.string().trim().min(1)
}).strict().refine((segment) => segment.end >= segment.start, {
  message: "Segment end must not precede its start", path: ["end"]
});

export const translationInputSchema = z.object({
  segments: z.array(translationSegmentSchema)
}).strict();

export const translationOptionsSchema = z.object({
  endpoint: z.string().url().default("http://127.0.0.1:1234/v1"),
  model: z.string().trim().min(1),
  apiKey: z.string().min(1).optional(),
  timeoutMs: z.number().int().positive().default(120_000)
}).strict();

const translatedTextsSchema = z.object({
  translations: z.array(z.string().trim().min(1))
}).strict();

const chatCompletionSchema = z.object({
  choices: z.array(z.object({
    message: z.object({ content: z.string() }).passthrough()
  })).min(1)
}).passthrough();

export type TranslationSegment = z.infer<typeof translationSegmentSchema>;
export type TranslationOptions = z.input<typeof translationOptionsSchema>;

export interface SegmentTranslator {
  translate(segments: readonly TranslationSegment[]): Promise<TranslationSegment[]>;
}

export class OpenAICompatibleTranslator implements SegmentTranslator {
  private readonly options: z.infer<typeof translationOptionsSchema>;

  constructor(options: TranslationOptions) {
    this.options = translationOptionsSchema.parse(options);
  }

  async translate(segments: readonly TranslationSegment[]): Promise<TranslationSegment[]> {
    const validated = translationInputSchema.parse({ segments }).segments;
    if (validated.length === 0) return [];

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), this.options.timeoutMs);
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (this.options.apiKey !== undefined) {
        headers.Authorization = `Bearer ${this.options.apiKey}`;
      }
      const response = await fetch(
        `${this.options.endpoint.replace(/\\/+$/, "")}/chat/completions`,
        {
          method: "POST",
          headers,
          signal: controller.signal,
          body: JSON.stringify({
            model: this.options.model,
            temperature: 0.2,
            messages: [
              {
                role: "system",
                content: "You are a professional English-to-Persian subtitle translator. Translate naturally into fluent, concise Persian suitable for subtitles. Preserve meaning, names, tone, and speaker intent. Do not add explanations. Return only valid JSON with exactly this shape: {\\"translations\\":[\\"...\\"]}. Keep one translated string for each input item, in the same order."
              },
              {
                role: "user",
                content: JSON.stringify({ segments: validated.map((segment) => segment.text) })
              }
            ]
          })
        }
      );
      if (!response.ok) {
        const detail = (await response.text()).slice(0, 1000);
        throw new Error(`Translation endpoint returned HTTP ${response.status}: ${detail}`);
      }
      const raw: unknown = await response.json();
      const completion = chatCompletionSchema.parse(raw);
      const content = completion.choices[0]?.message.content;
      if (content === undefined) throw new Error("Translation endpoint returned no message content.");
      const parsed: unknown = JSON.parse(content);
      const translated = translatedTextsSchema.parse(parsed).translations;
      if (translated.length !== validated.length) {
        throw new Error(`Expected ${validated.length} translations but received ${translated.length}.`);
      }
      return validated.map((segment, index) => ({
        start: segment.start,
        end: segment.end,
        text: translated[index]!
      }));
    } finally {
      clearTimeout(timeout);
    }
  }
}
