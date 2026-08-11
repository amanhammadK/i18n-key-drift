# multilingual-content-pipeline

Content translation and localization pipeline supporting multiple languages

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **translate** — Translate content to target language
- **localize** — Localize content for multiple regions

## Docker

```bash
docker build -t multilingual-content-pipeline .
docker run -p 8080:8080 --env-file .env multilingual-content-pipeline
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
