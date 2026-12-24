# Developing Folio

Use Python 3.12 and a virtual environment. Install the development lock file, which includes the runtime packages. Node.js is used only to check JavaScript syntax.

```bash
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
node --check folio/static/app.js
python -m pytest
python -m folio.benchmark
```

Tests use temporary databases. The provider integration uses mocked HTTP responses and requires no key. Run the end-to-end check with Chromium.

```bash
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python tests/browser_smoke.py
```

Set `CHROMIUM_PATH` to use an existing browser instead. Set `FOLIO_CAPTURE=1` to regenerate the README screenshot from the fictional dataset. The script launches and stops its own local server.

## Making changes

Keep pull requests focused. Include tests for behavioral changes. For ranking changes, include before-and-after scores and explain regressions at the question level. Update the README and benchmark expectations together when intentionally changing the baseline. Use fictional examples only.

Change direct dependencies in `requirements.in` or `requirements-dev.in`, then rebuild both lock files with uv on Python 3.12. Review transitive updates.

```bash
uv pip compile requirements.in -o requirements.txt --no-annotate --no-header
uv pip compile requirements-dev.in -o requirements-dev.txt --no-annotate --no-header
```

For container changes, follow the private workspace setup in the README. Confirm readiness, login, upload and persistence across a restart. Never commit an environment file or database.
