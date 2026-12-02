# Answer-service interface

Owner: Alimzhan (AI/ML). Consumers: Django API and React UI.

The web layer calls a service with this logical input:

```json
{
  "question": "string",
  "user_id": 42,
  "experience_level": "novice",
  "language": "ru"
}
```

The service returns:

```json
{
  "status": "answered",
  "short_answer": "string",
  "explanation": "string",
  "official_clause": {
    "id": 17,
    "article_number": "13.4",
    "title": "string",
    "text": "string",
    "source_url": "https://official.example/...",
    "last_updated": "2026-01-01"
  },
  "retrieval_score": 0.73,
  "guardrail": {
    "decision": "allow",
    "risk_score": 0.14,
    "attempts": 1
  }
}
```

Valid `status` values are `answered`, `no_source`, `blocked`, and `error`. If no sufficiently relevant official clause exists, the service must return `no_source` and empty answer fields. It must not generate a legal answer from model memory.

`GroundedAnswerService` checks the normalized exact cache first. On a miss it embeds the query, fuses pgvector cosine candidates with lexical candidates, reranks them locally, and checks a high-threshold semantic cache for the selected official clause. Only a remaining cache miss is sent to OpenAI for explanation. The model uses a strict JSON schema and must return a continuous verbatim quote from the retrieved text. The generated answer is accepted only after the source-only grounding guardrail passes. If the API key is absent, the request fails, the schema is invalid, or the quote cannot be verified, the service falls back to `ExtractiveAnswerService` while preserving the response contract.

Runtime configuration:

- `OPENAI_API_KEY` — optional secret; enables generation when present;
- `OPENAI_MODEL` — defaults to `gpt-6-luna`;
- `OPENAI_EMBEDDING_MODEL` — defaults to `text-embedding-3-small`;
- `OPENAI_EMBEDDING_DIMENSIONS` — fixed at `768` for the current schema;
- `OPENAI_TIMEOUT_SECONDS` — defaults to `20`;
- `OPENAI_MAX_OUTPUT_TOKENS` — defaults to `600`.

