import { llm, configured } from "./llm.js";

export async function extractSegments(content: string): Promise<string[]> {
  return content.split("\n\n").map((s) => s.trim()).filter(Boolean);
}

export async function translate(segment: string, lang: string): Promise<string> {
  if (!configured()) return `[${lang}] ${segment}`;
  return llm(`Translate to ${lang}, preserving meaning and tone:\n${segment}`, "You are a professional translator.");
}

export async function localizeAll(segments: string[], langs: string[]): Promise<Record<string, string[]>> {
  const out: Record<string, string[]> = {};
  for (const lang of langs) {
    const translated = [];
    for (const s of segments) translated.push(await translate(s, lang));
    out[lang] = translated;
  }
  return out;
}
