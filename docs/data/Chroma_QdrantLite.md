# Quick Prototype Vector DBs: Chroma & Qdrant Lite

## Table of Contents

1. [Why These Two?](#why-these-two)
2. [Chroma](#chroma)
   - [What It Is](#what-it-is)
   - [Install](#install)
   - [Quick Start](#quick-start-5-lines)
   - [Using OpenAI Embeddings](#using-openai-embeddings-instead)
   - [Key Features](#key-features)
   - [Limitations](#limitations)
3. [Qdrant (Local Mode)](#qdrant-local-mode)
   - [What It Is](#what-it-is-1)
   - [Install](#install-1)
   - [Quick Start](#quick-start)
   - [Advanced Filtering](#advanced-filtering-qdrants-strength)
   - [Key Features](#key-features-1)
   - [Limitations](#limitations-local-mode)
4. [Side-by-Side Comparison](#side-by-side-comparison)
5. [Decision Guide](#decision-guide)
6. [LangChain Integration](#langchain-integration-both)
   - [Chroma + LangChain](#chroma--langchain)
   - [Qdrant + LangChain](#qdrant--langchain)
7. [Omni-App Survey Analysis](#omni-app-survey-analysis-chroma-vs-qdrant-recommendation)
   - [Use Case Breakdown](#use-case-breakdown-by-frequency)
   - [The Key Insight](#the-key-insight)
   - [Recommendation: Chroma](#recommendation-chroma)
   - [Architecture Integration](#where-chroma-fits-in-the-architecture)
   - [Migration Path](#migration-path)
   - [Final Recommendation](#recommendation-for-this-project)
8. [Sources](#sources)

---

## Why These Two?

Both run **in-process** — no Docker, no server, no infra. `pip install` and go.
Perfect for prototyping RAG, semantic search, or recommendation features before committing to Milvus/Pinecone.

---

## Chroma

### What It Is
Open-source, Python-native embedding database. Designed for **developer velocity** — the SQLite of vector databases.

### Install
```bash
pip install chromadb
```

### Quick Start (5 lines)
```python
import chromadb

# In-memory (ephemeral — data lost on exit)
client = chromadb.Client()

# OR persistent (survives restart)
# client = chromadb.PersistentClient(path="./chroma_db")

# Create a collection
collection = client.create_collection("documents")

# Add documents — Chroma auto-embeds using Sentence Transformers
collection.add(
    documents=[
        "Fire safety inspection report for Building A",
        "Structural engineering calculation for steel beams",
        "Electrical wiring compliance checklist",
    ],
    ids=["doc1", "doc2", "doc3"],
    metadatas=[
        {"type": "inspection", "project": "JCP-25-01"},
        {"type": "calculation", "project": "JCP-25-02"},
        {"type": "checklist", "project": "JCP-25-01"},
    ],
)

# Query — returns most similar documents
results = collection.query(
    query_texts=["building fire safety"],
    n_results=2,
)
print(results["documents"])  # [['Fire safety inspection...', 'Electrical wiring...']]
print(results["distances"])  # [[0.45, 0.78]]
```

### Using OpenAI Embeddings Instead
```python
from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

ef = OpenAIEmbeddingFunction(
    api_key="sk-...",
    model_name="text-embedding-3-small"
)
collection = client.create_collection("documents", embedding_function=ef)
```

### Key Features
- **Auto-embedding**: Pass raw text, Chroma embeds it for you (default: Sentence Transformers)
- **Metadata filtering**: `where={"type": "inspection"}` on queries
- **Persistent mode**: Just swap `Client()` → `PersistentClient(path="./db")`
- **Multi-modal**: Supports image embeddings too
- **2025 Rust rewrite**: 4x faster writes/queries vs original Python impl

### Limitations
- **Single-node only** — no clustering/sharding
- **Not for production scale** — designed for <10M vectors
- **No advanced filtering** — basic metadata filters only (no payload-aware HNSW)
- **No hybrid search** — dense vectors only (no sparse/BM25)

---

## Qdrant (Local Mode)

### What It Is
Rust-based vector database with a **local mode** that runs entirely in-process via the Python client. Same API as the full server — prototype locally, deploy to production without code changes.

### Install
```bash
pip install qdrant-client
```

### Quick Start
```python
from qdrant_client import QdrantClient, models

# In-memory (ephemeral)
client = QdrantClient(":memory:")

# OR persistent (survives restart)
# client = QdrantClient(path="./qdrant_db")

# Create collection with vector config
client.create_collection(
    collection_name="documents",
    vectors_config=models.VectorParams(
        size=384,           # must match your embedding model dimension
        distance=models.Distance.COSINE,
    ),
)

# You bring your own embeddings (e.g. from sentence-transformers)
from sentence_transformers import SentenceTransformer
encoder = SentenceTransformer("all-MiniLM-L6-v2")  # 384-dim

docs = [
    "Fire safety inspection report for Building A",
    "Structural engineering calculation for steel beams",
    "Electrical wiring compliance checklist",
]
vectors = encoder.encode(docs).tolist()

# Upsert with payload (metadata)
client.upsert(
    collection_name="documents",
    points=[
        models.PointStruct(
            id=i,
            vector=v,
            payload={"text": doc, "type": t, "project": p}
        )
        for i, (v, doc, t, p) in enumerate(zip(
            vectors, docs,
            ["inspection", "calculation", "checklist"],
            ["JCP-25-01", "JCP-25-02", "JCP-25-01"],
        ))
    ],
)

# Search
query_vector = encoder.encode("building fire safety").tolist()
results = client.query_points(
    collection_name="documents",
    query=query_vector,
    limit=2,
)
for point in results.points:
    print(f"{point.payload['text']} (score: {point.score:.3f})")
```

### Advanced Filtering (Qdrant's Strength)
```python
# Filter + vector search combined
results = client.query_points(
    collection_name="documents",
    query=query_vector,
    query_filter=models.Filter(
        must=[
            models.FieldCondition(
                key="project",
                match=models.MatchValue(value="JCP-25-01"),
            )
        ]
    ),
    limit=5,
)
```

### Key Features
- **Same API local → production**: Swap `":memory:"` → `"http://localhost:6333"` — zero code changes
- **Payload-aware HNSW**: Filters applied DURING search, not after (much faster)
- **Hybrid search**: Dense + sparse vectors (BM25) in same query
- **Rich filtering**: Nested conditions, range filters, geo filters, full-text match
- **Quantization**: Scalar/binary quantization for memory savings
- **Multi-vector**: Store multiple vector types per point

### Limitations (Local Mode)
- **No auto-embedding** — you must generate vectors yourself (unlike Chroma)
- **~20K points recommended** for local mode (use server mode beyond that)
- **More boilerplate** — need to specify vector dimensions, distance metric upfront

---

## Side-by-Side Comparison

| Feature | Chroma | Qdrant Local |
|---------|--------|-------------|
| **Install** | `pip install chromadb` | `pip install qdrant-client` |
| **Lines to first query** | ~5 | ~15 |
| **Auto-embedding** | Yes (built-in) | No (bring your own) |
| **Persistence** | `PersistentClient(path=)` | `QdrantClient(path=)` |
| **Metadata filtering** | Basic (`where={}`) | Advanced (nested, range, geo) |
| **Hybrid search** | No | Yes (dense + sparse) |
| **Production path** | Limited (single-node) | Seamless (same API → server/cloud) |
| **Max scale (local)** | ~10M vectors | ~20K vectors (local mode) |
| **Language** | Rust (2025 rewrite) | Rust |
| **LangChain** | Yes | Yes |
| **LlamaIndex** | Yes | Yes |

---

## Decision Guide

```
Need a prototype in 10 minutes?
├── Yes, and I just have raw text → Chroma (auto-embeds for you)
├── Yes, but I need advanced filtering → Qdrant Local
└── Yes, and I want to go to production later → Qdrant Local (same API)

Scale expectations?
├── <1M vectors, staying small → Chroma
├── Will grow to millions → Qdrant (server mode)
└── Will grow to billions → Milvus
```

---

## LangChain Integration (Both)

### Chroma + LangChain
```python
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

vectorstore = Chroma.from_documents(
    documents=docs,
    embedding=OpenAIEmbeddings(),
    persist_directory="./chroma_langchain",
)
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})
```

### Qdrant + LangChain
```python
from langchain_qdrant import QdrantVectorStore
from langchain_openai import OpenAIEmbeddings

vectorstore = QdrantVectorStore.from_documents(
    documents=docs,
    embedding=OpenAIEmbeddings(),
    location=":memory:",
    collection_name="langchain_docs",
)
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})
```

---

---
---

# Omni-App Survey Analysis: Chroma vs Qdrant Recommendation

## Use Case Breakdown by Frequency

### 1. Weekly (High Frequency) — Core Daily Operations

> **Section 1: Daily Job Management** (items 1-8) + items 16, 25, 29

| # | Use Case | Data Operation | Type |
|:-:|----------|---------------|:----:|
| 1 | All jobs for a client | `WHERE client = 'X'` | SQL |
| 2 | Status of a job | `WHERE job_no = 'X'` | SQL |
| 3 | New jobs this week | `WHERE created_at > date` | SQL |
| 4 | Unpaid invoices | `WHERE status = 'unpaid'` | SQL |
| 5 | Monthly revenue | `SUM(amount) WHERE month = X` | SQL |
| 6 | Invoice for a job | `WHERE job_no = 'X'` | SQL |
| 7 | Jobs due soon | `WHERE due_date < threshold` | SQL |
| 8 | Search by project name | `WHERE name LIKE '%MGM%'` | SQL |
| 16 | Ongoing projects | `WHERE status = 'in_progress'` | SQL |
| 25 | Find quotation file | Document lookup by client/job | **Vector?** |
| 29 | Cancelled/revised jobs | `WHERE status IN ('cancelled','revised')` | SQL |

### 2. Monthly (Medium Frequency) — Reports & Aggregations

> **Sections 2-4** (items 9-24, 27-28, 30)

| # | Use Case | Data Operation | Type |
|:-:|----------|---------------|:----:|
| 9 | Income & expenses this month | `SUM() GROUP BY type WHERE month = X` | SQL |
| 10 | Jobs completed this month | `COUNT() WHERE status = 'done' AND month = X` | SQL |
| 11 | Revenue by client | `SUM(amount) GROUP BY client` | SQL |
| 12 | Count by job type | `COUNT() GROUP BY job_type` | SQL |
| 13 | Bank balance | `SELECT balance` or external API | SQL |
| 14 | Revenue vs last month | `SUM() WHERE month = X` vs `month = X-1` | SQL |
| 15 | Average job value | `AVG(amount)` | SQL |
| 17 | YTD revenue | `SUM(amount) WHERE year = current` | SQL |
| 18 | Revenue by quarter | `SUM() GROUP BY quarter` | SQL |
| 19 | Top clients by revenue | `GROUP BY client ORDER BY SUM() DESC LIMIT 5` | SQL |
| 20 | Monthly job count trend | `COUNT() GROUP BY month` | SQL |
| 21 | Client outstanding balances | `SUM(unpaid) GROUP BY client` | SQL |
| 22 | Expenses by category | `SUM() GROUP BY category` | SQL |
| 23 | Jobs in date range | `WHERE date BETWEEN start AND end` | SQL |
| 24 | Payments received | `WHERE type = 'payment' AND month = X` | SQL |
| 27 | Jobs with payment stages | `WHERE payment_type = 'staged'` | SQL |
| 28 | Bank statement | Document retrieval by month | **Vector?** |
| 30 | Annual comparison | `SUM() WHERE year = X` vs `year = Y` | SQL |

### 3. Rarely / Never

| # | Use Case | Data Operation | Type |
|:-:|----------|---------------|:----:|
| 26 | Find by receipt number | `WHERE receipt_no = 'X'` | SQL |

---

## The Key Insight

```
  ┌──────────────────────────────────────────────────────────────────┐
  │                                                                  │
  │   ~95% of high-frequency use cases = STRUCTURED SQL QUERIES      │
  │                                                                  │
  │   Only ~5% might benefit from vector/semantic search:            │
  │     - #25  Find quotation file (fuzzy doc matching)              │
  │     - #28  Bank statement retrieval                              │
  │     - Intent classification (routing user input to right agent)  │
  │                                                                  │
  └──────────────────────────────────────────────────────────────────┘
```

The finance_agent already handles the SQL queries via database tools.
A vector DB would only strengthen:

```
  1. Intent routing     — classify "ABC建築的所有工程" → job:list_by_client
  2. Document retrieval — fuzzy match quotation/invoice files
  3. Future RAG         — policy docs, procedure manuals (if added later)
```

---

## Recommendation: Chroma

### 1. Why Chroma Wins for Omni-App

```
  ┌─────────────────────┬───────────────────────────────────────┬──────────────────┐
  │       Factor        │           Your Situation              │     Winner       │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Vector search       │ Light — intent routing +              │                  │
  │ volume              │ occasional doc search                 │ Chroma (simpler) │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Filtering needs     │ Heavy filtering is SQL-based          │ Chroma (no need  │
  │                     │ (Supabase), not vector-based          │ for Qdrant HNSW) │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Auto-embedding      │ Store raw text queries/intents,       │ Chroma           │
  │                     │ not pre-compute vectors               │ (built-in)       │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Team bandwidth      │ Small team, already managing          │ Chroma           │
  │                     │ Supabase + LangGraph                  │ (less setup)     │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Scale               │ ~30 use cases x ~1000 variations      │ Chroma           │
  │                     │ = <50K vectors max                    │ (handles easily) │
  ├─────────────────────┼───────────────────────────────────────┼──────────────────┤
  │ Production path     │ Production queries hit Supabase,      │ Chroma (stays    │
  │                     │ not the vector DB                     │ lightweight)     │
  └─────────────────────┴───────────────────────────────────────┴──────────────────┘
```

### 2. Why Qdrant Would Be Overkill

```
  Qdrant feature                    Omni-app needs it?
  ──────────────────────────────    ─────────────────────────────────
  Payload-aware HNSW filtering      NO — filtering happens in Supabase SQL
  Hybrid search (dense + sparse)    NO — queries are SQL or semantic, not both
  Production scaling path           NO — vector DB is a supporting component
  Multi-vector per point            NO — single embedding per intent/doc
  Clustering / sharding             NO — <50K vectors total
```

---

## Where Chroma Fits in the Architecture

### 1. Intent Classification Flow

```
  User Input: "ABC建築的所有工程？"
       │
       ▼
  ┌──────────────────────────────────────────────────────────────┐
  │                 Chroma (Intent Classifier)                   │
  │                                                              │
  │  ~1000 intent examples embedded                              │
  │  "show jobs for client" → intent: job:list_by_client         │
  │  "unpaid invoices"      → intent: invoice:list_unpaid        │
  │  "revenue this month"   → intent: finance:monthly_revenue    │
  └──────────────────────────┬───────────────────────────────────┘
                             │ matched intent
                             ▼
  ┌──────────────────────────────────────────────────────────────┐
  │              Finance Agent (LangGraph)                       │
  │                                                              │
  │  intent: job:list_by_client                                  │
  │  → SQL tool → Supabase                                       │
  │  → WHERE client LIKE '%ABC%'                                 │
  └──────────────────────────┬───────────────────────────────────┘
                             │ structured results
                             ▼
                      Chat / Preview UI
```

### 2. Survey Architecture Alignment (case1 / case2)

```
  case1: Single-domain
  ─────────────────────────────────────────────────────────────────
  user_input
    → Chroma: classify intent → [job:list_by_client]
    → finance_agent → SQL tools → results → chatbox

  case2: Multi-domain
  ─────────────────────────────────────────────────────────────────
  user_input
    → Chroma: classify intents → [finance:jobs, hr:employees, ...]
    → planner routes to multiple agents:
       ├─ finance_agent → SQL tools → results
       ├─ hr_agent      → SQL tools → results
       └─ abc_agent     → SQL tools → results
    → aggregator → chatbox

  Scale: 10 domains x 10 intents x 10 variations = ~1000 vectors
         (well within Chroma's comfort zone)
```

---

## Migration Path

```
  NOW                    LATER (if needed)           FUTURE (if needed)
  ───────────────────    ────────────────────────    ──────────────────
  Chroma (in-memory)     Chroma (persistent)         Qdrant or Milvus
  - Intent routing       - + Document search          - Multi-tenant
  - POC / dev            - + RAG knowledge base       - Millions of vectors
  - <50K vectors         - <1M vectors                - Advanced filtering
  - pip install          - Same code, add path=       - Architecture change
```

---

## Recommendation for This Project

For **omni-app** (finance agent RAG, template knowledge base):

1. **Start with Chroma** for the first POC — zero friction, auto-embeds, good enough for testing retrieval quality
2. **Move to Qdrant** if you need filtered search (e.g. "find similar quotations for THIS client only") or hybrid search
3. **Move to Milvus/Zilliz** only if you hit millions of vectors or need multi-tenant enterprise scale

---

## Sources
- [ChromaDB Tutorial — DataCamp](https://www.datacamp.com/tutorial/chromadb-tutorial-step-by-step-guide)
- [ChromaDB Docs — Embedding Functions](https://docs.trychroma.com/docs/embeddings/embedding-functions)
- [Qdrant Quickstart — Official Docs](https://qdrant.tech/documentation/quickstart/)
- [Qdrant Local Mode — DeepWiki](https://deepwiki.com/qdrant/qdrant-client/2.2-local-mode)
- [Chroma vs Qdrant — Airbyte](https://airbyte.com/data-engineering-resources/chroma-db-vs-qdrant)
- [Chroma vs Qdrant Local Development — Zen Van Riel](https://zenvanriel.com/ai-engineer-blog/chroma-vs-qdrant-local-development/)
- [Qdrant vs Chroma Comparison — Zilliz](https://zilliz.com/comparison/qdrant-vs-chroma)
- [Best Vector Databases 2026 — Firecrawl](https://www.firecrawl.dev/blog/best-vector-databases)
