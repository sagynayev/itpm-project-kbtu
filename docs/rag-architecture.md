# Hybrid RAG architecture

## Knowledge base

The source of truth is the official Russian PDD act in ИПС «Әділет». The parser stores each paragraph in source order with its heading, point, closest official anchor, effective date, and SHA-256. The rulebook, road sign catalogue, and answer service query the same active references. The catalogue serves copies of the official sign illustrations from `frontend/public/sign-images/`. The original paths from Figure 2 are recorded in `data/pdd_sign_images.json`.

`build_embeddings` sends only missing or changed active fragments to `text-embedding-3-small` in batches. Each 768-dimensional vector is stored beside the official fragment in Neon PostgreSQL through `pgvector`. HNSW indexes use cosine distance for both law fragments and cached questions.

## Request flow

1. Respond locally to greetings, help requests, verified questions, and direct lookups by sign number.
2. Handle known out-of-scope questions locally and check the exact cache. For a named chapter overview, load passages directly from that chapter.
3. For other questions, retrieve lexical candidates and use a query embedding when current vectors exist. Luna can also receive a question without a strong rule match. The generation input includes the current table of contents and information about the study materials.
4. Rank exact sign identifiers first. For other candidates, combine cosine similarity, IDF-weighted lexical evidence, reciprocal rank, and matching rule patterns.
5. Check the semantic answer cache for the selected clause at cosine similarity `0.965` or higher. Questions with numbers, negations, or exceptions use the exact cache.
6. The model receives the best fragments and related subpoints. Answers about specific rules require a supporting quote. Introductory explanations and study guidance can use the outline and document context. Strong local matches can produce an extractive answer if generation fails.

The semantic cache is scoped by language, learner level, pipeline version, embedding model, selected law reference, and the current source hash. A law update automatically invalidates stale cached answers.

Follow-ups use the latest topic and up to two intervening questions in the current dialogue. The context helps interpret the request. Official fragments supply the evidence for the answer. Context-dependent answers use an exact cache key that includes a digest of the selected questions.

## Cost controls

- identical normalized questions skip embeddings and generation;
- very similar questions skip generation after one inexpensive embedding;
- embeddings for unchanged law fragments are never rebuilt;
- out-of-scope patterns are rejected before any model call;
- generation failures fall back to stored official text;
- rule explanations are cached for 30 days, known scope refusals for 24 hours, and study guidance and temporary extractive fallbacks for 5 minutes;
- the question endpoint is throttled per authenticated user;
- admin and `/api/public/stats/` expose vector coverage and cache usage.

## Operations

```bash
python manage.py import_pdd ../data/pdd_official_ru.jsonl --prune
python manage.py build_embeddings
python manage.py audit_knowledge_base --require-embeddings
```

Changing the embedding model, dimensions, fusion weights, or cache policy requires a new `PDD_PIPELINE_VERSION`. Changing vector dimensions also requires a database migration.
