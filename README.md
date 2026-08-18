# Multilingual Content Pipeline

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Node.js 18+](https://img.shields.io/badge/Node.js-18+-green.svg)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.3+-blue.svg)](https://www.typescriptlang.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

Enterprise-grade content translation and localization pipeline supporting 12+ languages with automatic language detection, readability analysis, cultural adaptation suggestions, and translation confidence scoring. Delivered as an MCP server for AI-assisted localization workflows.

## Features

- **Multi-Language Support** — 12 languages: English, Spanish, French, German, Portuguese, Italian, Japanese, Chinese, Korean, Arabic, Hindi, Russian
- **Automatic Language Detection** — Character and word pattern analysis with confidence scoring
- **Translation Confidence** — Quality estimation based on sentence structure, technical terms, and language pair difficulty
- **Cultural Adaptation** — Detection of idioms, currency formats, date formats, and spelling variants
- **Readability Analysis** — Flesch-Kincaid scoring for translated content
- **Segment-Based Translation** — Content splitting for accurate paragraph-level translation
- **LLM-Powered Translation** — AI translation preserving meaning and tone
- **MCP Server** — Seamless integration with localization tools and workflows

## Architecture

```
multilingual-content-pipeline/
├── src/
│   ├── core.ts            # Language detection, confidence scoring, cultural analysis
│   ├── workflow.ts        # Pipeline orchestration
│   ├── activities/
│   │   ├── index.ts       # Activity implementations (extract, translate, localize)
│   │   └── llm.ts         # LLM integration for translation
│   ├── llm.ts             # OpenAI API client
│   ├── mcpServer.ts       # MCP tool definitions and routing
│   └── index.ts           # Express server with SSE transport
├── tests/
├── Dockerfile
└── tsconfig.json
```

### Pipeline Flow

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Detect     │ →  │   Extract    │ →  │  Translate   │ →  │   Localize   │
│   Language   │    │   Segments   │    │   (LLM)      │    │   (Culture)  │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

## Installation

### Prerequisites

- Node.js 18+
- npm

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd multilingual-content-pipeline

# Install dependencies
npm install

# Copy environment configuration
cp .env.example .env
# Edit .env with your credentials
```

### Docker

```bash
docker build -t multilingual-content-pipeline .
docker run -p 8080:8080 --env-file .env multilingual-content-pipeline
```

## Usage

### Start the Server

```bash
npm run dev
# or
npm start
```

The server starts on port `8080` by default.

### Health Check

```bash
curl http://localhost:8080/health
```

### MCP Integration

Connect via SSE:

- **SSE Endpoint:** `http://localhost:8080/sse`
- **Message Endpoint:** `http://localhost:8080/message`

## API

### MCP Tools

#### `localize_content`

Translates and localizes content into multiple target languages.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `content` | string | Yes | Source content to translate |
| `languages` | string | Yes | Comma-separated language codes (e.g., `es,fr,de`) |

**Response:**

```json
{
  "status": "completed",
  "sourceLanguage": "en",
  "languageConfidence": 0.95,
  "targetLanguages": ["es", "fr"],
  "translatedContent": {
    "es": { "confidence": 0.82, "culturalNotes": ["Currency format detected"] },
    "fr": { "confidence": 0.78, "culturalNotes": ["Idiom detected: 'break a leg'"] }
  },
  "overallConfidence": 0.80,
  "readabilityScore": 8.5,
  "readabilityGrade": "High School",
  "culturalNotes": ["Idiom detected: 'break a leg' - may need cultural adaptation"]
}
```

## Supported Languages

| Code | Language | Detection Pattern |
|------|----------|-------------------|
| `en` | English | Latin alphabet, common words |
| `es` | Spanish | Accented characters (á, é, í, ó, ú, ñ) |
| `fr` | French | Diacritics (à, â, é, è, ê, ë, ç, œ) |
| `de` | German | Umlauts (ä, ö, ü, ß) |
| `pt` | Portuguese | Tildes and accents (ã, õ, ç, á) |
| `it` | Italian | Accented vowels (à, è, é, ì, í, ò, ó, ù) |
| `ja` | Japanese | Hiragana/Katakana (U+3040–U+309F, U+30A0–U+30FF) |
| `zh` | Chinese | CJK Unified Ideographs (U+4E00–U+9FFF) |
| `ko` | Korean | Hangul Syllables (U+AC00–U+D7AF) |
| `ar` | Arabic | Arabic block (U+0600–U+06FF) |
| `hi` | Hindi | Devanagari block (U+0900–U+097F) |
| `ru` | Russian | Cyrillic block (U+0400–U+04FF) |

## Translation Confidence Factors

| Factor | Effect |
|--------|--------|
| Long sentences (>50 words) | -0.10 |
| Very short sentences (<10 words) | -0.05 |
| Technical terms (3+) | -0.15 |
| High number density | -0.05 |
| Difficult language pair (en↔ja, en↔zh) | -0.20 |
| Cultural adaptation needed (en↔ar, en↔ja) | Note generated |

## Cultural Adaptation Detection

| Pattern | Suggestion |
|---------|------------|
| English idioms | "Break a leg" → Cultural adaptation needed |
| Currency ($) | Convert to local currency format |
| Date formats (MM/DD/YYYY) | Convert to locale-appropriate format |
| 12-hour time (AM/PM) | Consider 24-hour format |
| US spelling (color, center) | Consider local spelling variant |

## Readability Metrics

| Metric | Description |
|--------|-------------|
| Flesch-Kincaid | U.S. school grade level |
| Grade Level | Elementary, Middle School, High School, College, Graduate |
| Avg Words/Sentence | Mean sentence length |
| Avg Syllables/Word | Word complexity measure |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `8080` | Server port |
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for translation |
| `OPENAI_BASE_URL` | No | `https://api.openai.com/v1` | OpenAI API base URL |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model for translation |

## Testing

```bash
npm test
```

## License

MIT License. See [LICENSE](LICENSE) for details.
