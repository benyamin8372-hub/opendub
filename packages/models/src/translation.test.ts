import { describe, expect, it } from "vitest";
import { OpenAICompatibleTranslator } from "./translation.js";

describe("OpenAICompatibleTranslator", () => {
  it("translates text while preserving original timestamps and order", async () => {
    const originalFetch = globalThis.fetch;
    let requestBody: unknown;
    globalThis.fetch = async (_input, init) => {
      requestBody = JSON.parse(String(init?.body));
      return new Response(JSON.stringify({
        choices: [{ message: { content: JSON.stringify({ translations: ["سلام.", "خوش آمدید."] }) } }]
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    };
    try {
      const translator = new OpenAICompatibleTranslator({
        endpoint: "http://127.0.0.1:1234/v1", model: "local-test"
      });
      const result = await translator.translate([
        { start: 0, end: 1.2, text: "Hello." },
        { start: 1.3, end: 2.8, text: "Welcome." }
      ]);
      expect(result).toEqual([
        { start: 0, end: 1.2, text: "سلام." },
        { start: 1.3, end: 2.8, text: "خوش آمدید." }
      ]);
      expect(requestBody).toMatchObject({ model: "local-test", temperature: 0.2 });
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("rejects a response with the wrong number of translations", async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => new Response(JSON.stringify({
      choices: [{ message: { content: JSON.stringify({ translations: [] }) } }]
    }), { status: 200 });
    try {
      const translator = new OpenAICompatibleTranslator({ model: "local-test" });
      await expect(translator.translate([{ start: 0, end: 1, text: "Hello." }]))
        .rejects.toThrow("Expected 1 translations but received 0");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("does not make a network request for an empty transcript", async () => {
    const translator = new OpenAICompatibleTranslator({ model: "local-test" });
    await expect(translator.translate([])).resolves.toEqual([]);
  });
});
