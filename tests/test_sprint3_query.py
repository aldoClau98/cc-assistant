"""
test_sprint3_query.py

Script di test automatici livello 1 per Sprint 3, senza pytest.

Changelog
- 2026-06-15: versione finale aggiornata
- 2026-06-15: rimosso il test obsoleto sul comportamento stub
- 2026-06-15: aggiunta gestione backend degradato con SKIP controllato
- 2026-06-15: aggiunto timeout-aware reporting per distinguere fail reali e fail derivati

Scopo
- Eseguire test automatici locali senza dipendere da pytest
- Verificare in modo deterministico l'API attuale di Sprint 3
- Salvare un report sintetico su file e stampare un riepilogo leggibile a terminale

Come eseguire
- Avviare prima il backend locale, ad esempio su http://127.0.0.1:8000
- Eseguire poi:
  python3 test_sprint3_query.py
"""

from __future__ import annotations

import statistics
import sys
import time
import traceback
import uuid
from pathlib import Path

import requests


API_BASE = "http://127.0.0.1:8000"
QUERY_URL = f"{API_BASE}/api/query/"
HEALTH_URL = f"{API_BASE}/api/health"
OLLAMA_URL = "http://127.0.0.1:11434"

DEFAULT_TIMEOUT = 90
LATENCY_RUNS = 3
MAX_AVG_LATENCY_SECONDS = 10
MAX_SINGLE_LATENCY_SECONDS = 20
LONG_INPUT_TIMEOUT = 300

REPORT_FILE = Path("test_sprint3_report.txt")

BACKEND_UNAVAILABLE_MSG = f"Backend non raggiungibile su {API_BASE}. Avvia il server prima di eseguire i test."


def _post_query(text: str, session_id: str | None = None, timeout: int = DEFAULT_TIMEOUT) -> requests.Response:
    payload = {"text": text}
    if session_id is not None:
        payload["session_id"] = session_id
    return requests.post(QUERY_URL, json=payload, timeout=timeout)


def _is_backend_up() -> bool:
    try:
        resp = requests.get(HEALTH_URL, timeout=10)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def _assert_backend_is_up() -> None:
    if not _is_backend_up():
        raise AssertionError(BACKEND_UNAVAILABLE_MSG)


def _ollama_responding() -> bool:
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        return resp.status_code in (200, 404)
    except requests.RequestException:
        return False


def test_health_endpoint_is_available() -> None:
    print("\n[TEST] Health: verifico che il backend sia attivo e raggiungibile.")
    resp = requests.get(HEALTH_URL, timeout=10)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data, dict)
    assert data.get("status") == "ok"
    assert "service" in data
    assert "version" in data


def test_query_endpoint_end_to_end() -> None:
    print("\n[TEST] E2E base: verifico endpoint, status code e schema della risposta.")
    _assert_backend_is_up()
    resp = _post_query(text="Che cosa sono gli SFR nei Common Criteria?", session_id="test-sprint3-e2e")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data, dict)
    assert "answer" in data
    assert "sources" in data
    assert "references" in data
    assert isinstance(data["answer"], str)
    assert isinstance(data["sources"], list)
    assert isinstance(data["references"], str)


def test_query_rejects_empty_text() -> None:
    print("\n[TEST] Validazione input: verifico che text vuoto venga rifiutato con HTTP 400.")
    _assert_backend_is_up()
    resp = _post_query(text="   ", session_id="test-empty", timeout=30)
    assert resp.status_code == 400, resp.text


def test_query_requires_text_field() -> None:
    print("\n[TEST] Validazione schema: verifico che il campo text sia obbligatorio.")
    _assert_backend_is_up()
    resp = requests.post(QUERY_URL, json={"session_id": "missing-text"}, timeout=30)
    assert resp.status_code in (400, 422), resp.text


def test_answer_contract_basic() -> None:
    print("\n[TEST] Contratto risposta: verifico answer, sources e references.")
    _assert_backend_is_up()
    resp = _post_query(text="Spiega la differenza tra SFR e SAR nei Common Criteria.", session_id="test-contract")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data["answer"], str)
    assert data["answer"].strip() != ""
    assert len(data["answer"]) < 4000
    assert isinstance(data["sources"], list)
    assert len(data["sources"]) > 0
    assert isinstance(data["references"], str)
    assert data["references"].strip() != ""


def test_sources_are_coherent_and_unique() -> None:
    print("\n[TEST] Sources: verifico lista coerente, stringhe valide e assenza di duplicati.")
    _assert_backend_is_up()
    resp = _post_query(text="Che cos'è l'attack potential nei Common Criteria?", session_id="test-sources", timeout=LONG_INPUT_TIMEOUT)
    if not resp.ok:
        if not _ollama_responding():
            raise RuntimeError("SKIP: backend attivo ma Ollama non risponde; test non eseguibile in modo affidabile.")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    sources = data["sources"]
    assert isinstance(sources, list)
    assert len(sources) > 0
    assert all(isinstance(item, str) and item.strip() for item in sources)
    assert len(sources) == len(set(sources))


def test_references_include_session_id_when_provided() -> None:
    print("\n[TEST] References: verifico inclusione del session_id esplicito.")
    _assert_backend_is_up()
    session_id = "test-references-explicit"
    resp = _post_query(text="Che cosa sono i security objectives?", session_id=session_id, timeout=LONG_INPUT_TIMEOUT)
    if not resp.ok:
        if not _ollama_responding():
            raise RuntimeError("SKIP: backend attivo ma Ollama non risponde; test non eseguibile in modo affidabile.")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    references = data["references"]
    assert isinstance(references, str)
    assert references.strip() != ""
    assert session_id in references


def test_session_id_is_auto_generated_when_missing() -> None:
    print("\n[TEST] Session ID automatico: verifico che venga generato se mancante.")
    _assert_backend_is_up()
    resp = _post_query(text="Che cosa sono i SAR nei Common Criteria?", session_id=None)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    references = data["references"]
    assert isinstance(references, str)
    assert "session_id=" in references
    session_value = references.split("session_id=")[-1].strip()
    assert session_value != ""


def test_same_input_same_session_gives_stable_contract() -> None:
    print("\n[TEST] Stabilità: ripeto la stessa query nella stessa sessione.")
    _assert_backend_is_up()
    session_id = "test-repeatability"
    answers = []
    references_list = []
    for _ in range(3):
        resp = _post_query(text="Che differenza c'è tra SFR e SAR nei Common Criteria?", session_id=session_id)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        answers.append(data["answer"])
        references_list.append(data["references"])
    for answer in answers:
        assert answer.strip() != ""
        assert len(answer) < 4000
    for references in references_list:
        assert session_id in references


def test_different_sessions_produce_distinct_references() -> None:
    print("\n[TEST] Isolamento sessioni: verifico references diverse per session_id diversi.")
    _assert_backend_is_up()
    resp_a = _post_query(text="Che cosa sono gli SFR?", session_id="session-A")
    resp_b = _post_query(text="Che cosa sono gli SFR?", session_id="session-B")
    assert resp_a.status_code == 200, resp_a.text
    assert resp_b.status_code == 200, resp_b.text
    data_a = resp_a.json()
    data_b = resp_b.json()
    assert "session-A" in data_a["references"]
    assert "session-B" in data_b["references"]
    assert data_a["references"] != data_b["references"]


def test_long_input_is_handled_without_contract_break() -> None:
    print("\n[TEST] Input lungo: verifico che una query estesa non rompa il contratto della risposta.")
    _assert_backend_is_up()
    if not _ollama_responding():
        raise RuntimeError("SKIP: Ollama non è disponibile, salto il test di input lungo per evitare un timeout certo.")
    long_text = ("Spiega il significato di SFR, SAR, TOE, TSF e ETR nei Common Criteria. " * 20).strip()
    resp = _post_query(text=long_text, session_id="test-long-input", timeout=LONG_INPUT_TIMEOUT)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data["answer"], str)
    assert data["answer"].strip() != ""
    assert len(data["answer"]) < 4000
    assert isinstance(data["sources"], list)
    assert isinstance(data["references"], str)


def test_path_without_trailing_slash_is_redirect_or_success() -> None:
    print("\n[TEST] Path API: verifico comportamento coerente su /api/query senza slash finale.")
    _assert_backend_is_up()
    resp = requests.post(
        f"{API_BASE}/api/query",
        json={"text": "Che cosa sono i SAR?", "session_id": "test-path"},
        timeout=30,
        allow_redirects=False,
    )
    assert resp.status_code in (200, 307, 308), resp.text


def test_latency_basic() -> None:
    print("\n[TEST] Prestazioni base: misuro latenza media e latenza massima singola.")
    _assert_backend_is_up()
    timings = []
    for _ in range(LATENCY_RUNS):
        unique_session = f"test-latency-{uuid.uuid4()}"
        start = time.perf_counter()
        resp = _post_query(text="Che cosa sono i SAR nei Common Criteria?", session_id=unique_session, timeout=DEFAULT_TIMEOUT)
        elapsed = time.perf_counter() - start
        assert resp.status_code == 200, resp.text
        timings.append(elapsed)
    avg_latency = statistics.mean(timings)
    max_latency = max(timings)
    print(f"[INFO] Latenze rilevate: {[round(t, 3) for t in timings]}")
    print(f"[INFO] Latenza media: {avg_latency:.3f}s")
    print(f"[INFO] Latenza massima: {max_latency:.3f}s")
    assert avg_latency < MAX_AVG_LATENCY_SECONDS, f"Latenza media troppo alta: {avg_latency:.3f}s (soglia: {MAX_AVG_LATENCY_SECONDS}s)"
    assert max_latency < MAX_SINGLE_LATENCY_SECONDS, f"Latenza singola troppo alta: {max_latency:.3f}s (soglia: {MAX_SINGLE_LATENCY_SECONDS}s)"


def run_all_tests() -> list[dict]:
    tests = [
        test_health_endpoint_is_available,
        test_query_endpoint_end_to_end,
        test_query_rejects_empty_text,
        test_query_requires_text_field,
        test_answer_contract_basic,
        test_sources_are_coherent_and_unique,
        test_references_include_session_id_when_provided,
        test_session_id_is_auto_generated_when_missing,
        test_same_input_same_session_gives_stable_contract,
        test_different_sessions_produce_distinct_references,
        test_long_input_is_handled_without_contract_break,
        test_path_without_trailing_slash_is_redirect_or_success,
        test_latency_basic,
    ]

    results = []
    print("=" * 72)
    print("CC-ASSISTANT | Sprint 3 | Test automatici senza pytest")
    print("=" * 72)

    suite_start = time.perf_counter()
    backend_failed = False

    for test_func in tests:
        test_name = test_func.__name__
        start = time.perf_counter()

        if backend_failed and test_name not in ("test_health_endpoint_is_available",):
            elapsed = time.perf_counter() - start
            print(f"[SKIP] {test_name} ({elapsed:.3f}s)")
            results.append({"name": test_name, "status": "SKIP", "elapsed": elapsed, "error": "backend degradato"})
            continue

        try:
            test_func()
            elapsed = time.perf_counter() - start
            print(f"[PASS] {test_name} ({elapsed:.3f}s)")
            results.append({"name": test_name, "status": "PASS", "elapsed": elapsed, "error": ""})
        except RuntimeError as exc:
            elapsed = time.perf_counter() - start
            msg = str(exc)
            if msg.startswith("SKIP:"):
                print(f"[SKIP] {test_name} ({elapsed:.3f}s)")
                print(f"       {msg}")
                results.append({"name": test_name, "status": "SKIP", "elapsed": elapsed, "error": msg})
                backend_failed = True
            else:
                print(f"[FAIL] {test_name} ({elapsed:.3f}s)")
                print(f"       {msg}")
                results.append({"name": test_name, "status": "FAIL", "elapsed": elapsed, "error": msg})
                if "Ollama" in msg or "timeout" in msg.lower():
                    backend_failed = True
        except Exception as exc:
            elapsed = time.perf_counter() - start
            error_text = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            print(f"[FAIL] {test_name} ({elapsed:.3f}s)")
            print(f"       {error_text}")
            results.append({"name": test_name, "status": "FAIL", "elapsed": elapsed, "error": error_text})
            if isinstance(exc, requests.exceptions.RequestException):
                backend_failed = True

    suite_elapsed = time.perf_counter() - suite_start
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    skipped = sum(1 for r in results if r["status"] == "SKIP")

    print("\n" + "=" * 72)
    print("RIEPILOGO FINALE")
    print("=" * 72)
    print(f"Totale test : {len(results)}")
    print(f"Passati     : {passed}")
    print(f"Falliti     : {failed}")
    print(f"Saltati     : {skipped}")
    print(f"Tempo suite : {suite_elapsed:.3f}s")

    return results


def save_report(results: list[dict]) -> None:
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    lines = []
    lines.append("CC-ASSISTANT | Sprint 3 | Report test automatici")
    lines.append("=" * 72)
    lines.append(f"Totale test : {len(results)}")
    lines.append(f"Passati     : {passed}")
    lines.append(f"Falliti     : {failed}")
    lines.append(f"Saltati     : {skipped}")
    lines.append("")
    for item in results:
        lines.append(f"{item['status']:4} | {item['name']} | {item['elapsed']:.3f}s")
        if item["error"]:
            lines.append(f"       {item['error']}")
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n[INFO] Report salvato in: {REPORT_FILE.resolve()}")


def main() -> int:
    results = run_all_tests()
    save_report(results)
    failed = sum(1 for r in results if r["status"] == "FAIL")
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
