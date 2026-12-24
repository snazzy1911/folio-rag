# HTTP API

Use the same origin as the UI. Requests that change state or submit a question require the header `X-Folio: 1`. Supply HTTP Basic credentials in password-protected deployments. The examples target the loopback demo.

```bash
curl -fsS http://127.0.0.1:8000/ask \
  -H 'X-Folio: 1' -H 'Content-Type: application/json' \
  -d '{"q":"How much is the stipend?","mode":"Hybrid","generate":false}'

curl -fsS http://127.0.0.1:8000/evaluate
```

| Method and path | Behavior |
|---|---|
| `GET /data` | Document metadata, labeled questions and generation availability |
| `POST /upload` | Multipart field `file` containing a PDF, UTF-8 TXT or Markdown file. Returns its ID. |
| `GET /docs-text/{id}` | Original file name and extracted text |
| `DELETE /remove/{id}` | Delete a document and all associated test questions |
| `POST /ask` | Send `q` (1–500 characters), optional `mode` (Hybrid, BM25 or TF-IDF) and optional `generate` (default false) |
| `POST /case` | Save a question with `{"q":"When is launch?","target":1}`. The target must be an existing document ID. |
| `DELETE /case/{id}` | Delete a test question |
| `GET /evaluate` | Cached strategy metrics and ranks, invalidated by library or label changes |
| `POST /evaluate` | Force a fresh benchmark, including new timings |
| `GET /openapi.json` | Machine-readable endpoint and request schemas |

An answer contains `kind`, `answer` and an ordered `hits` array. Citation [1] refers to the first hit. Each hit includes the document ID, name, one-based passage number and text. A hit indicates a retrieval match. It does not guarantee that the text supports a claim.

Add `?report=true` to either evaluation endpoint to receive metrics, labels and document metadata from a consistent snapshot. Ranks are keyed by question ID. A zero rank indicates a miss. An empty benchmark yields no rows.

Expect 401 for missing or invalid credentials, 403 for rejected origin or header checks, 404 for unknown resources, 413 for oversized requests, 422 for invalid input, 429 for throttling and 503 for temporary storage or upload contention.
