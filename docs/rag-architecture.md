# Hybrid RAG architecture

## Knowledge base

The source of truth is the official Russian PDD act in ИПС «Әділет». The parser stores one addressable official fragment per `LawReference`, including its heading, point, anchor URL, effective date, and SHA-256. The current snapshot contains 883 active fragments. Removed fragments are marked inactive instead of remaining searchable.

`build_embeddings` sends only missing or changed active fragments to `text-embedding-3-small` in batches. Each 768-dimensional vector is stored beside the official fragment in Neon PostgreSQL through `pgvector`. HNSW indexes use cosine distance for both law fragments and cached questions.

## Request flow

1. Normalize the question and check the exact shared cache. A hit makes no OpenAI call.
2. Reject known out-of-scope or trivial patterns locally. These results are cached for 24 hours.
3. Create one query embedding only when valid law vectors exist.
4. Retrieve lexical candidates with token overlap/IDF and semantic candidates with cosine similarity.
5. Locally rerank the union: 56% semantic similarity, 34% lexical score, 10% reciprocal-rank signal.
6. For the selected official clause, check semantic answer cache at cosine similarity `0.965` or higher.
7. Only a cache miss calls the generation model. It receives the question and one retrieved official fragment, never the whole database.
8. Require a verbatim supporting quote and run the source-only grounding guardrail. Otherwise return the extractive fallback.

The semantic cache is scoped by language, learner level, pipeline version, embedding model, selected law reference, and the current source hash. A law update automatically invalidates stale cached answers.

## Cost controls

- identical normalized questions skip embeddings and generation;
- very similar questions skip generation after one inexpensive embedding;
- embeddings for unchanged law fragments are never rebuilt;
- out-of-scope patterns are rejected before any model call;
- generation failures fall back to stored official text;
- generated answers are cached for 30 days, `no_source` for 24 hours, and temporary extractive fallbacks for 5 minutes;
- the question endpoint is throttled per authenticated user;
- admin and `/api/public/stats/` expose vector coverage and cache usage.

## Operations

```bash
python manage.py import_pdd ../data/pdd_official_ru.jsonl --prune
python manage.py build_embeddings
python manage.py audit_knowledge_base --require-embeddings
```

Changing the embedding model, dimensions, fusion weights, or cache policy requires a new `PDD_PIPELINE_VERSION`. Changing vector dimensions also requires a database migration.
