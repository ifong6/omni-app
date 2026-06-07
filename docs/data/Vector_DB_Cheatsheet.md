# Vector Database & Embeddings Cheat Sheet

## 1. How Similarity Search Works

### Step 1: Convert words to numbers (embeddings)

```
"cat"    = [0.2,  -0.1,  0.8,  0.3 ...]
"kitten" = [0.21, -0.09, 0.79, 0.31...]  ← Very close to "cat"
"car"    = [-0.5,  0.7,  -0.2, 0.1 ...]  ← Very different
```

**Core rule:**
- Close vectors = Similar meaning
- Distant vectors = Different meaning

### What each dimension represents

Each number in the vector captures a **semantic feature**:

| Dimension | Conceptual Question |
|-----------|-------------------|
| Dim 1 | "How animal-like is this word?" |
| Dim 2 | "How small/cute is this concept?" |
| Dim 3 | "How likely to be found indoors?" |
| ... | ... |
| Dim 50 | "How associated with movement?" |

Real models have **384 to 3072 dimensions** — humans can't interpret individual dims, but the model learns them during training.

### What the values mean

| Value | Meaning |
|-------|---------|
| **Positive** | Presence of a semantic feature |
| **Negative** | Absence or opposite of that feature |
| **Near zero** | Neutral / irrelevant for that feature |
| **Magnitude** (abs value) | Strength of the feature |

---

## 2. Embedding Models

An embedding model converts raw data (text, images) into fixed-length vectors.

| Model | Dimensions | Provider | Speed | Quality |
|-------|-----------|----------|-------|---------|
| `all-MiniLM-L6-v2` | 384 | Sentence Transformers | Fast | Good |
| `text-embedding-3-small` | 1536 | OpenAI | Medium | Great |
| `text-embedding-3-large` | 3072 | OpenAI | Slow | Best |
| `voyage-3` | 1024 | Voyage AI | Medium | Great |
| `BGE-M3` | 1024 | BAAI | Medium | Great (multilingual) |

**Rule of thumb**: More dimensions = better quality but more storage/compute.

---

## 3. Distance Metrics

How we measure "closeness" between two vectors:

### Cosine Similarity (most common)
```
similarity = cos(angle between vectors)
Range: -1 to 1
1  = identical direction (same meaning)
0  = perpendicular (unrelated)
-1 = opposite direction (opposite meaning)
```
Best for: **text similarity** — ignores magnitude, focuses on direction.

### Euclidean Distance (L2)
```
distance = straight-line distance between points
Range: 0 to infinity
0 = identical
Smaller = more similar
```
Best for: when **magnitude matters** (e.g. image features).

### Dot Product (Inner Product)
```
score = sum of element-wise products
Range: -inf to +inf
Higher = more similar
```
Best for: **pre-normalized vectors** or when magnitude encodes importance.

### Quick Pick
```
Text search?         → Cosine Similarity
Image search?        → Euclidean (L2)
Already normalized?  → Dot Product (fastest)
Not sure?            → Cosine Similarity
```

---

## 4. Indexing Algorithms

How vector DBs make search fast (instead of comparing every vector):

### FLAT (Brute Force)
```
Compare query against ALL vectors
+ Perfect accuracy (100% recall)
- Slowest (O(n) per query)
Use: <10K vectors, or when accuracy is critical
```

### IVF (Inverted File Index)
```
1. Cluster vectors into buckets (Voronoi cells)
2. At query time, only search nearby buckets

+ Fast for medium datasets
- Must choose nprobe (how many buckets to search)
Use: 100K–10M vectors
```

### HNSW (Hierarchical Navigable Small World)
```
1. Build a multi-layer graph of vectors
2. Search top layer (sparse) → drill down to bottom (dense)

+ Best recall/speed tradeoff
+ No training needed
- High memory usage (stores graph in RAM)
Use: Default choice for most cases
```

### DiskANN
```
Like HNSW but stores graph on SSD, not RAM
+ Handles datasets larger than RAM
- Slightly slower than in-memory HNSW
Use: Billions of vectors on a budget
```

### Quick Pick
```
< 10K vectors    → FLAT
10K – 1M         → HNSW (default)
1M – 100M        → IVF + quantization
> 100M (no RAM)  → DiskANN
```

---

## 5. Quantization (Compression)

Reduce memory by compressing vectors:

| Method | How | Memory Savings | Quality Loss |
|--------|-----|---------------|-------------|
| **Scalar (SQ)** | Float32 → Int8 | 4x smaller | Minimal |
| **Product (PQ)** | Split vector into subgroups, codebook lookup | 10-50x smaller | Moderate |
| **Binary** | Each dim → 1 bit | 32x smaller | Significant |

**When to use**: Dataset doesn't fit in RAM, or you need to cut costs.

---

## 6. The Search Pipeline

```
User Query: "building fire safety report"
      │
      ▼
┌──────────────┐
│ Embed Query  │  → [0.12, -0.05, 0.87, ...]  (same model used for indexing)
└──────┬───────┘
       ▼
┌──────────────┐
│ ANN Search   │  → Find top-K nearest neighbors via HNSW/IVF
└──────┬───────┘
       ▼
┌──────────────┐
│ Post-Filter  │  → Apply metadata filters (date, type, client)
└──────┬───────┘
       ▼
┌──────────────┐
│ Re-Rank      │  → (Optional) Cross-encoder re-ranks top results
└──────┬───────┘
       ▼
  Top K Results with scores
```

**Critical rule**: The query MUST be embedded with the **same model** used to embed the documents. Mixing models = garbage results.

---

## 7. Key Concepts Glossary

| Term | Definition |
|------|-----------|
| **Embedding** | Fixed-length vector representation of data (text, image, audio) |
| **Vector** | Array of numbers, e.g. `[0.2, -0.1, 0.8]` |
| **Dimension** | Length of the vector (384, 1536, etc.) |
| **Collection** | A group of vectors (like a DB table) |
| **ANN** | Approximate Nearest Neighbor — fast but not 100% exact |
| **KNN** | K-Nearest Neighbors — exact but slow |
| **Recall** | % of true nearest neighbors found (HNSW ~95-99%) |
| **Top-K** | Return the K most similar results |
| **Payload / Metadata** | Extra data attached to each vector (tags, dates, IDs) |
| **Hybrid Search** | Combine dense vectors (semantic) + sparse vectors (keyword/BM25) |
| **Re-ranking** | Second pass that re-scores results with a heavier model |
| **Chunking** | Splitting long documents into smaller pieces before embedding |
| **RAG** | Retrieval-Augmented Generation — search vectors → feed to LLM |

---

## 8. Chunking Strategies

Long documents must be split before embedding (most models cap at 512 tokens):

| Strategy | How | Best For |
|----------|-----|----------|
| **Fixed size** | Every N characters/tokens | Simple, predictable |
| **Sentence** | Split on sentence boundaries | General text |
| **Paragraph** | Split on `\n\n` | Structured docs |
| **Recursive** | Try large chunks first, split smaller if too big | LangChain default |
| **Semantic** | Group sentences by similarity | Best quality, slowest |

**Overlap**: Always overlap chunks by 10-20% to avoid losing context at boundaries.

```
Chunk 1: [sentence 1, sentence 2, sentence 3]
Chunk 2: [sentence 3, sentence 4, sentence 5]  ← sentence 3 overlaps
```

---

## 9. RAG Pattern (Retrieval-Augmented Generation)

```
User: "What's our refund policy for cancelled jobs?"
      │
      ▼
① Embed query → vector
      │
      ▼
② Search vector DB → top 3 relevant chunks
      │
      ▼
③ Build prompt:
   "Given this context:
    [chunk1: Cancellation policy states...]
    [chunk2: Refund timeline is 30 days...]
    [chunk3: Exceptions include...]

    Answer the user's question: What's our refund policy?"
      │
      ▼
④ LLM generates answer grounded in retrieved context
      │
      ▼
   "Our refund policy for cancelled jobs is 30 days
    from cancellation date, except for..."
```

**Why RAG > fine-tuning**:
- No retraining needed when data changes
- Source attribution (you know which doc the answer came from)
- Cheaper and faster to update

---

## 10. Common Pitfalls

| Pitfall | Why It Happens | Fix |
|---------|---------------|-----|
| Bad search results | Mixed embedding models for index vs query | Use the SAME model everywhere |
| Missing relevant docs | Chunks too large (exceed model token limit) | Chunk to 256-512 tokens with overlap |
| Slow queries | FLAT index on large dataset | Switch to HNSW |
| High memory usage | Float32 vectors + HNSW graph | Add scalar quantization |
| Metadata filter returns 0 | Filter applied AFTER ANN search pruned results | Use payload-aware index (Qdrant) or pre-filter |
| Duplicate results | Same doc chunked into overlapping pieces all match | Deduplicate by doc_id in post-processing |
| Hallucinated answers | LLM ignores retrieved context | Add "Only answer based on the provided context" to prompt |
