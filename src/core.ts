const LANGUAGE_PATTERNS: Record<string, { chars: RegExp; words: RegExp; score: number }> = {
  en: { chars: /[a-z]/g, words: /\b(the|is|are|was|were|have|has|been|will|would|could|should|can|may|might|must|shall|to|of|in|for|on|with|at|by|from|as|into|through|during|before|after|above|below|between|out|off|over|under|again|further|then|once)\b/gi, score: 0 },
  es: { chars: /[Ã¡Ã©Ã­Ã³ÃºÃ±Â¿Â¡]/g, words: /\b(el|la|los|las|es|son|estÃ¡|estÃ¡n|tiene|tienen|haber|ser|estar|como|pero|por|para|sin|sobre|entre|hasta|desde|durante|antes|despuÃ©s|mÃ¡s|menos|tambiÃ©n|aunque|porque|cuando|donde|quien|cual)\b/gi, score: 0 },
  fr: { chars: /[Ã Ã¢Ã¤Ã©Ã¨ÃªÃ«Ã¯Ã®Ã´Ã¹Ã»Ã¼Ã¿Ã§Å“Ã¦]/g, words: /\b(le|la|les|est|sont|avoir|Ãªtre|comme|mais|pour|avec|dans|sur|entre|sans|sous|chez|depuis|pendant|avant|aprÃ¨s|aussi|encore|toujours|jamais|peut|doit|va)\b/gi, score: 0 },
  de: { chars: /[Ã¤Ã¶Ã¼ÃŸ]/g, words: /\b(der|die|das|ist|sind|hat|haben|werden|kann|soll|wird|fÃ¼r|mit|von|auf|aus|bei|nach|Ã¼ber|unter|zwischen|durch|gegen|ohne|seit|wÃ¤hrend|vor|hinter|neben|zwischen)\b/gi, score: 0 },
  pt: { chars: /[Ã£ÃµÃ§Ã¡Ã©Ã­Ã³ÃºÃ¢ÃªÃ´]/g, words: /\b(o|a|os|as|Ã©|sÃ£o|ter|ser|estar|como|mas|para|com|por|entre|sobre|atÃ©|desde|durante|antes|depois|tambÃ©m|ainda|jÃ¡|nunca|sempre|pode|deve)\b/gi, score: 0 },
  it: { chars: /[Ã Ã¨Ã©Ã¬Ã­Ã®Ã²Ã³Ã¹Ãº]/g, words: /\b(il|la|le|Ã¨|sono|avere|essere|come|ma|per|con|da|in|su|tra|fra|sopra|sotto|dopo|prima|anche|ancora|sempre|mai|puÃ²|deve)\b/gi, score: 0 },
  ja: { chars: /[\u3040-\u309f\u30a0-\u30ff]/g, words: /[\u3040-\u309f\u30a0-\u30ff]+/g, score: 0 },
  zh: { chars: /[\u4e00-\u9fff]/g, words: /[\u4e00-\u9fff]+/g, score: 0 },
  ko: { chars: /[\uac00-\ud7af]/g, words: /[\uac00-\ud7af]+/g, score: 0 },
  ar: { chars: /[\u0600-\u06ff]/g, words: /[\u0600-\u06ff]+/g, score: 0 },
  hi: { chars: /[\u0900-\u097f]/g, words: /[\u0900-\u097f]+/g, score: 0 },
  ru: { chars: /[\u0400-\u04ff]/g, words: /[\u0400-\u04ff]+/g, score: 0 },
};

function detectLanguage(text: string): { language: string; confidence: number; scores: Record<string, number> } {
  const scores: Record<string, number> = {};

  for (const [lang, patterns] of Object.entries(LANGUAGE_PATTERNS)) {
    const charMatches = (text.match(patterns.chars) || []).length;
    const wordMatches = (text.match(patterns.words) || []).length;
    scores[lang] = (charMatches * 2 + wordMatches * 5) / text.length * 100;
  }

  const sorted = Object.entries(scores).sort(([, a], [, b]) => b - a);
  const best = sorted[0];
  const second = sorted[1];
  const confidence = best[1] > 0 ? Math.min(1, best[1] / (best[1] + (second?.[1] || 0) + 1)) : 0;

  return { language: best[0], confidence: Math.round(confidence * 100) / 100, scores };
}

function estimateTranslationConfidence(text: string, sourceLang: string, targetLang: string): { confidence: number; factors: string[] } {
  let confidence = 0.8;
  const factors: string[] = [];

  const sentenceCount = text.split(/[.!?]+/).filter(s => s.trim().length > 0).length;
  const avgSentenceLength = text.length / Math.max(sentenceCount, 1);

  if (avgSentenceLength > 50) {
    confidence -= 0.1;
    factors.push("Long sentences may reduce translation accuracy");
  } else if (avgSentenceLength < 10) {
    confidence -= 0.05;
    factors.push("Very short sentences - context may be limited");
  } else {
    factors.push("Good sentence length for translation");
  }

  const technicalPattern = /\b(api|sdk|url|http|json|xml|sql|regex|crud|rest|grpc|oauth|jwt|html|css|cdn|ci\/cd)\b/gi;
  const techCount = (text.match(technicalPattern) || []).length;
  if (techCount > 3) {
    confidence -= 0.15;
    factors.push(`${techCount} technical terms detected - may need specialized translation`);
  } else if (techCount > 0) {
    confidence -= 0.05;
    factors.push("Some technical terms present");
  }

  const numberPattern = /\d+\.?\d*/g;
  const numbers = (text.match(numberPattern) || []).length;
  if (numbers > text.split(/\s+/).length * 0.3) {
    confidence -= 0.05;
    factors.push("High number density - formatting may need attention");
  }

  const difficultPairs: [string, string][] = [["en", "ja"], ["en", "zh"], ["en", "ar"], ["fr", "ja"], ["de", "zh"]];
  if (difficultPairs.some(([a, b]) => (sourceLang === a && targetLang === b) || (sourceLang === b && targetLang === a))) {
    confidence -= 0.2;
    factors.push(`Language pair ${sourceLang}-${targetLang} is structurally very different`);
  }

  const culturalPairs: [string, string][] = [["en", "ar"], ["en", "ja"], ["en", "zh"], ["en", "ko"]];
  if (culturalPairs.some(([a, b]) => (sourceLang === a && targetLang === b) || (sourceLang === b && targetLang === a))) {
    factors.push("Cultural adaptation may be needed for idioms and expressions");
  }

  confidence = Math.max(0.1, Math.min(1, Math.round(confidence * 100) / 100));
  return { confidence, factors };
}

function computeReadability(text: string): { fleschKincaid: number; grade: string; avgWordsPerSentence: number; avgSyllablesPerWord: number } {
  const sentences = text.split(/[.!?]+/).filter(s => s.trim().length > 0);
  const words = text.split(/\s+/).filter(w => w.length > 0);

  const avgWordsPerSentence = words.length / Math.max(sentences.length, 1);

  const countSyllables = (word: string): number => {
    const clean = word.toLowerCase().replace(/[^a-z]/g, "");
    if (clean.length <= 3) return 1;
    let count = 0;
    const vowels = "aeiouy";
    let prevVowel = false;
    for (const char of clean) {
      const isVowel = vowels.includes(char);
      if (isVowel && !prevVowel) count++;
      prevVowel = isVowel;
    }
    if (clean.endsWith("e") && count > 1) count--;
    return Math.max(1, count);
  };

  const totalSyllables = words.reduce((sum, w) => sum + countSyllables(w), 0);
  const avgSyllablesPerWord = totalSyllables / Math.max(words.length, 1);

  const fkScore = 0.39 * avgWordsPerSentence + 11.8 * avgSyllablesPerWord - 15.59;

  let grade = "College";
  if (fkScore <= 5) grade = "Elementary";
  else if (fkScore <= 8) grade = "Middle School";
  else if (fkScore <= 12) grade = "High School";
  else if (fkScore <= 16) grade = "College";
  else grade = "Graduate";

  return {
    fleschKincaid: Math.round(fkScore * 10) / 10,
    grade,
    avgWordsPerSentence: Math.round(avgWordsPerSentence * 10) / 10,
    avgSyllablesPerWord: Math.round(avgSyllablesPerWord * 10) / 10,
  };
}

function suggestCulturalAdaptations(text: string, targetLang: string): string[] {
  const suggestions: string[] = [];
  const lower = text.toLowerCase();

  const idiomPatterns = [/\bbreak a leg\b/i, /\bit's raining cats and dogs\b/i, /\bhit the nail on the head\b/i, /\blet the cat out of the bag\b/i, /\bbite the bullet\b/i, /\bpiece of cake\b/i];
  for (const pattern of idiomPatterns) {
    if (pattern.test(text)) {
      suggestions.push(`Idiom detected: "${text.match(pattern)?.[0]}" - may need cultural adaptation for ${targetLang}`);
    }
  }

  if (lower.includes("mr.") || lower.includes("mrs.") || lower.includes("ms.") || lower.includes("dr.")) {
    suggestions.push("Name titles may need localization for target culture");
  }

  if (/\$\d+/.test(text)) {
    suggestions.push("Currency format ($) detected - convert to local currency format");
  }

  if (/\d{1,2}\/\d{1,2}\/\d{2,4}/.test(text)) {
    suggestions.push("Date format detected - convert to locale-appropriate format");
  }

  if (/(am|pm)/i.test(text)) {
    suggestions.push("12-hour time format detected - consider 24-hour format for many locales");
  }

  if (/\bcolor\b/i.test(text) || /\bcenter\b/i.test(text) || /\borganization\b/i.test(text)) {
    suggestions.push("US English spelling detected - consider local spelling variant");
  }

  return suggestions;
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  let content = "";
  let targetLangs: string[] = ["es"];

  try {
    const parsed = JSON.parse(input);
    content = parsed.content || parsed.text || parsed.source || "";
    targetLangs = parsed.languages
      ? (Array.isArray(parsed.languages) ? parsed.languages : String(parsed.languages).split(",").map((s: string) => s.trim()))
      : targetLangs;
  } catch {
    content = input;
  }

  if (!content) {
    return {
      status: "completed", input, error: "No content provided",
      translatedContent: null, confidence: 0, readabilityScore: null, culturalNotes: [],
    };
  }

  const detected = detectLanguage(content);
  const readability = computeReadability(content);

  const results: Record<string, any> = {};
  for (const lang of targetLangs) {
    const conf = estimateTranslationConfidence(content, detected.language, lang);
    const cultural = suggestCulturalAdaptations(content, lang);
    results[lang] = { confidence: conf, culturalNotes: cultural };
  }

  const avgConfidence = Object.values(results).reduce((sum: number, r: any) => sum + r.confidence.confidence, 0) / targetLangs.length;

  return {
    status: "completed", input,
    sourceLanguage: detected.language,
    languageConfidence: detected.confidence,
    allLanguageScores: detected.scores,
    targetLanguages: targetLangs,
    translatedContent: results,
    overallConfidence: Math.round(avgConfidence * 100) / 100,
    readabilityScore: readability.fleschKincaid,
    readabilityGrade: readability.grade,
    avgWordsPerSentence: readability.avgWordsPerSentence,
    avgSyllablesPerWord: readability.avgSyllablesPerWord,
    culturalNotes: targetLangs.flatMap(lang => results[lang]?.culturalNotes || []),
    timestamp: new Date().toISOString(),
  };
}
