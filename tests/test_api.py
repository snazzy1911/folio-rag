import io
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app import Settings, create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(tmp_path / "test.db")), headers={"X-Folio": "1"}) as c:
        yield c


def test_demo(client):
    data = client.get("/data").json()
    assert len(data["documents"]) == 9
    assert len(data["cases"]) == 12
    assert client.get("/").headers["cache-control"] == "no-store"
    assert client.get("/static/app.js").is_success
    assert client.get("/docs-text/999").status_code == 404
    assert client.get("/docs-text/999999999999999999999999").status_code == 422


def test_upload_label_and_delete(client):
    initial = client.get("/evaluate").json()
    name = "Launch.md"
    upload = client.post("/upload", files={"file": (name, b"Zephyr launches in October.")})
    assert upload.status_code == 201
    doc_id = upload.json()["id"]
    assert client.get(f"/docs-text/{doc_id}").json()["name"] == name
    assert client.post("/upload", files={"file": (name, b"Another copy.")}).status_code == 422
    for mode in ("Hybrid", "BM25", "TF-IDF"):
        result = client.post("/ask", json={"q": "When does Zephyr launch?", "mode": mode}).json()
        assert result["hits"][0]["id"] == doc_id
        assert "October. [1]" in result["answer"]
    label = {"q": "Zephyr", "target": doc_id}
    assert client.post("/case", json=label).status_code == 204
    assert client.post("/case", json=label).status_code == 204
    assert all(r["ranks"]["13"] == 1 for r in client.get("/evaluate").json())
    assert client.delete(f"/remove/{doc_id}").status_code == 204
    assert client.get(f"/docs-text/{doc_id}").status_code == 404
    assert client.post("/case", json=label).status_code == 422
    assert client.post("/ask", json={"q": "Zephyr", "mode": "BM25"}).json()["hits"] == []
    assert [r["ranks"] for r in client.get("/evaluate").json()] == [r["ranks"] for r in initial]


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("bad.txt", b"\xff"),
        ("scan.pdf", b"invalid"),
        ("stop.md", b"the and"),
        ("doc.txt", b"x" * 200001),
        ("tool.exe", b"abc"),
        ("empty.txt", b""),
    ],
)
def test_invalid_files(client, name, raw):
    assert client.post("/upload", files={"file": (name, raw)}).status_code == 422


def test_pdf(client):
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=300, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 25 120 Td (Kestrel project) Tj ET")
    page[NameObject("/Contents")] = stream
    raw = io.BytesIO()
    pdf.write(raw)
    r = client.post("/upload", files={"file": ("note.pdf", raw.getvalue())})
    assert r.status_code == 201
    assert client.get(f"/docs-text/{r.json()['id']}").json()["body"] == "Kestrel project"


def test_request_limits(client):
    assert client.post("/upload", content=b"x" * 2020001).status_code == 413
    assert client.post("/ask", json={"q": "   "}).status_code == 422
    assert client.post("/ask", json={"q": "vacation", "mode": "random"}).status_code == 422
    assert (
        client.post(
            "/ask", json={"q": "vacation"}, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert client.post("/ask", json={"q": "vacation"}, headers={"X-Folio": ""}).status_code == 403
    for _ in range(6):
        assert client.post("/evaluate").is_success
    assert client.post("/evaluate").status_code == 429


def test_prod(tmp_path):
    db = tmp_path / "prod.db"
    with pytest.raises(ValueError, match="FOLIO_PASSWORD"):
        Settings(db, production=True)
    password = secrets.token_urlsafe()
    config = Settings(db, production=True, password=password)
    with TestClient(create_app(config), headers={"X-Folio": "1"}) as c:
        assert c.get("/healthz").is_success and c.get("/readyz").is_success
        for path in ["/", "/data", "/static/app.js", "/evaluate", "/openapi.json"]:
            assert c.get(path).status_code == 401
        c.auth = ("folio", password)
        assert c.get("/data").json()["documents"] == []
        assert c.get("/evaluate").json() == []
        assert c.post("/ask", json={"q": "Policy"}).json()["hits"] == []
        assert c.post("/upload", files={"file": ("a.txt", b"First upload")}).is_success
    with TestClient(create_app(config)) as c:
        c.auth = ("folio", password)
        assert c.get("/data").json()["documents"][0]["sample"] == 0


def test_remote_requires_opt_in_and_valid_citations(tmp_path, monkeypatch):
    calls = []

    def provider(url, **kwargs):
        calls.append(kwargs["json"])
        if len(calls) > 2:
            raise httpx.TimeoutException("timeout")
        text = "Use VPN [1]" if len(calls) == 1 else "Unknown [99]"
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"finish_reason": "stop", "message": {"content": text}}]},
        )

    monkeypatch.setattr(httpx, "post", provider)
    with TestClient(
        create_app(Settings(tmp_path / "test.db", api_key="fake")), headers={"X-Folio": "1"}
    ) as c:
        query = {"q": "VPN"}
        assert c.post("/ask", json=query).json()["kind"] == "Source excerpts"
        assert not calls
        query["generate"] = True
        assert c.post("/ask", json=query).json()["answer"] == "Use VPN [1]"
        assert calls[0]["store"] is False
        assert c.post("/ask", json=query).json()["kind"] == "Fallback excerpts"
        assert c.post("/ask", json=query).json()["kind"] == "Fallback excerpts"


def test_consistent_report_and_stable_ids(client):
    assert client.delete("/case/12").status_code == 204
    assert client.post("/case", json={"q": "New question", "target": 1}).is_success
    assert client.delete("/case/12").status_code == 404
    snapshot = client.post("/evaluate?report=true").json()
    assert snapshot["cases"][-1]["id"] == 13
    assert len(snapshot["documents"]) == 9
    for metrics in snapshot["results"]:
        assert set(metrics["ranks"]) == {str(case["id"]) for case in snapshot["cases"]}
