import { extractSegments, localizeAll } from "./activities/index.js";

export async function run(args: any): Promise<any> {
  const segments = await extractSegments(args.content);
  const langs = (args.languages || "es").split(",").map((s: string) => s.trim());
  const localized = await localizeAll(segments, langs);
  return { configured: configured(), segmentCount: segments.length, languages: langs, localized };
}
