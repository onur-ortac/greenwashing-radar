from fastapi.testclient import TestClient

from greenradar.api import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_analyze_and_ask(synthetic_pdf):
    rep, data = synthetic_pdf
    files = {"file": ("r.pdf", data, "application/pdf")}
    r = client.post("/analyze", files=files, data={"use_llm": "false"})
    assert r.status_code == 200
    body = r.json()
    assert body["language"] == "tr" and body["kpis"]
    assert set(rep.planted_flags) <= {f["code"] for f in body["flags"]}
    r = client.post("/ask", files=files, data={"question": "net sıfır hedefi nedir?"})
    assert r.status_code == 200 and r.json()["sources"]


def test_ask_scanned_pdf(scanned_pdf):
    files = {"file": ("scan.pdf", scanned_pdf, "application/pdf")}
    r = client.post("/ask", files=files, data={"question": "net zero?"})
    assert r.status_code == 200 and r.json()["mode"] == "no_text"


def test_rejects_non_pdf():
    r = client.post("/analyze", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415
