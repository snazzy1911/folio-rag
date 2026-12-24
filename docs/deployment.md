# Operating Folio

Use one application process per workspace with SQLite on persistent local disk. The included Compose configuration binds to `127.0.0.1:8000`, runs as UID 10001, drops Linux capabilities, mounts a writable data volume and temporary directory, and keeps the rest of the filesystem read-only.

## Configuration

Compose reads `.env` next to `compose.yaml`. Direct Uvicorn launches read exported environment variables. Values already exported by your shell can take precedence over Compose's file.

| Variable | Default | Purpose |
|---|---|---|
| `FOLIO_ENV` | `development` locally, `production` in Docker | Development seeds new databases. Production requires a password and skips seeding. |
| `FOLIO_DB` | `folio.db` locally, `data/folio.db` in native production, `/data/folio.db` in Docker | Path to the SQLite database |
| `FOLIO_PASSWORD` | Empty | HTTP Basic password for username `folio`. Production requires at least 16 characters. |
| `OPENAI_API_KEY` | Empty | Enables the opt-in generation control |
| `FOLIO_MODEL` | `gpt-4.1-mini` | OpenAI Chat Completions model |

Start with a fresh directory. Create a password with a password manager or `openssl rand -hex 24`. Copy `.env.example` to `.env`, set the password and restrict file access with `chmod 600 .env` on Unix. Keep the key empty for local-only retrieval.

```bash
docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:8000/readyz
curl --user folio http://127.0.0.1:8000/data
```

The second curl command prompts for the password. A new production volume should show empty document and question arrays. Existing databases retain their data, including any imported samples. Take a backup before upgrading. The original two-table schema migrates automatically on startup.

## Network and access

- Keep the service on loopback or behind a private, authenticated HTTPS reverse proxy. Basic credentials require transport encryption. Preserve the original Host header and restrict accepted hostnames at the proxy.
- Enforce a 2.1 MB body limit, timeouts, request concurrency and per-client rate limits at the edge. Never log Authorization headers, request bodies, response bodies or API keys.
- The application allows 30 questions, 10 uploads, 6 forced evaluation runs and 60 other edits per minute per process. Failed authentication attempts have a separate shared limit of 30 per minute. A 429 response includes Retry-After. These limits reset on restart.
- Monitor `GET /healthz` for liveness and `GET /readyz` for database reads. Both endpoints are intentionally unauthenticated. Alert on repeated 5xx responses, low disk space, container restarts and slow retrieval.
- Rotate credentials by changing the environment and running `docker compose up -d --force-recreate --wait`. Review [security considerations](../SECURITY.md) before sharing access.

## Capacity and backups

The collection accepts 100 documents, one million extracted characters total, 200,000 characters per file and 100 test questions. Uploads are limited to 2 MB and text PDFs to 100 pages. OCR is outside the current scope. One PDF is processed at a time. Limit the service to trusted uploaders.

Store encrypted backups outside the repository. The example uses the SQLite backup API to obtain a consistent snapshot. Choose an unused destination and protect the directory.

```bash
umask 077
mkdir -p "$HOME/folio-backups"
backup="$HOME/folio-backups/folio-$(date +%Y%m%d-%H%M%S).db"
docker compose exec -T folio python -c '
import sqlite3, tempfile, sys
with tempfile.TemporaryDirectory() as temp:
    path = temp + "/copy.db"
    db = sqlite3.connect(path)
    sqlite3.connect("/data/folio.db").backup(db)
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    db.close()
    with open(path, "rb") as stream:
        sys.stdout.buffer.write(stream.read())
' > "$backup"
```

Test restores in a separate workspace. Copy the backup to a fresh database path, set `FOLIO_DB` to that path in a native production process with a strong password, and verify document counts and test results before switching traffic. Avoid copying a live database file directly.

Use `docker compose down` to stop while keeping the volume. The `-v` flag removes data. Before a release, run the checks in [CONTRIBUTING.md](../CONTRIBUTING.md), back up the volume, then rebuild. For rollback keep the prior image and a compatible pre-upgrade backup.
