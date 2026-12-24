# Folio

**Document Q&A with traceable answers and a built-in retrieval benchmark.**

Upload a PDF, text file or Markdown document. Ask a question, open the exact passages behind the answer, then compare how three search strategies rank the same evidence.

[Quick start](#quick-start) · [Benchmark](#retrieval-benchmark) · [Deployment](docs/deployment.md) · [API](docs/api.md) · [Development](CONTRIBUTING.md)

![Folio showing a remote work question, three numbered sources and a retrieval comparison table](docs/folio.png)

## Quick start

Use Python 3.12. The local demo includes nine fictional documents and twelve labeled questions. It runs without an API key or a frontend build step.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Open [localhost:8000](http://localhost:8000).

1. Ask **How much is the home office stipend?** Click the citation to see the original passage.
2. Upload a document and choose **BM25**, **TF-IDF** or **Hybrid** in the question bar.
3. In **Evaluation**, add a question and select the document that should answer it. Run the evaluation to inspect ranks and export a JSON report.

The default answer quotes matching sentences. For generated answers, set `OPENAI_API_KEY` in the server environment before startup and select **Generate with OpenAI** in the UI. Each enabled request sends the question and up to three passages to OpenAI and may incur charges. Evaluations always run locally. [Privacy and limitations](SECURITY.md)

## Retrieval benchmark

Run `python -m folio.benchmark` to reproduce these results from the [bundled dataset](folio/demo.json), independently of your local database.

| Strategy | Recall@1 | Recall@3 | MRR |
|:---|---:|---:|---:|
| BM25 | 75.0% | 91.7% | 0.833 |
| TF-IDF | **91.7%** | **100%** | **0.958** |
| Hybrid | 75.0% | **100%** | 0.875 |

TF-IDF ranked the expected document first on 11 of 12 questions. Both TF-IDF and Hybrid found it in the top three on every question. The small sample illustrates the comparison. Use representative, held-out questions to select a strategy for your collection.

- **Recall@k** is the fraction of questions whose single expected document appears in the first *k* results.
- **Mean reciprocal rank (MRR)** averages 1/rank across questions. Missing documents score zero.
- **Latency** in the dashboard is mean retrieval time per question for a run. It excludes indexing, network requests and answer generation. It varies by machine.

These metrics measure document ranking. Generated answer quality and factual support require separate review.

## How it works

```mermaid
flowchart LR
    A[PDF / TXT / MD] --> B[Validate and extract]
    B --> C[(SQLite)]
    C --> D[Cached passage index]
    Q[Question] --> E[Rank passages]
    D --> E
    E --> F[Top 3 distinct documents]
    F --> G[Local excerpts]
    F -. Opt in .-> H[OpenAI]
    G --> I[Answer with citations]
    H --> I
    C --> J[Labeled questions]
    J --> K[Compare all strategies]
    D --> K
    K --> L[Metrics and JSON report]
```

FastAPI serves the API and a plain HTML, CSS and JavaScript interface. SQLite stores extracted text and evaluation labels. The search service uses 180-word windows with 30 words of overlap, rebuilding its in-memory index when the document revision changes.

| Strategy | Implementation |
|:---|:---|
| BM25 | Word matching with term saturation and document length normalization |
| TF-IDF | Cosine similarity over character sequences of length 3–5 |
| Hybrid | Reciprocal rank fusion of the two lexical rankings with a constant of 10 |

Folio uses lexical retrieval throughout. It has no embedding model or external vector database.

## Run a private workspace

The Docker Compose profile starts with an empty persistent volume, requires a password and listens on the loopback interface. It is designed for one small, trusted workspace.

```bash
cp .env.example .env
# Set FOLIO_PASSWORD in .env to a unique random value of at least 16 characters.
docker compose up -d --build --wait
```

Sign in at [localhost:8000](http://localhost:8000) as `folio`. Every signed-in user can read and delete the same documents. Keep the local demo private. Review the [deployment guide](docs/deployment.md) before exposing a service to a network.

## Repository map

| Path | Responsibility |
|:---|:---|
| [app.py](app.py) | FastAPI routes and application factory |
| [folio/](folio/) | Ingestion, storage, retrieval, generation and access controls |
| [folio/static/](folio/static/) | Browser interface and local assets |
| [tests/](tests/) | API, ranking, persistence and Chromium checks |
| [.github/workflows/](.github/workflows/) | Automated code, browser and container checks |
