"""Evals aturan maskapai.

Dijalankan dengan Python dari api/.venv:
    python evals/run.py retrieval             pencarian kata kunci, tanpa API
    python evals/run.py retrieval --gemini    pencarian hybrid dengan embedding Gemini
    python evals/run.py answers [--limit N]   jawaban agent asli (memakai kuota Gemini)

Hasil ditulis ke evals/results/.
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
API = HERE.parent / "api"
sys.path.insert(0, str(API))

import retrieval  # noqa: E402
from db import connect  # noqa: E402

CASES = json.loads((HERE / "policy_cases.json").read_text(encoding="utf-8"))


def gemini_client():
    from dotenv import load_dotenv

    from agent import create_client

    load_dotenv(API / ".env")
    return create_client()


def run_retrieval(use_gemini: bool, conn=None) -> dict:
    """Recall@3: sumber yang diharapkan ada di tiga hasil teratas. Kasus tanpa sumber dilewati."""
    conn = conn or connect()
    embedder = retrieval.GeminiEmbedder(gemini_client()) if use_gemini else None
    rows = []
    for case in (c for c in CASES if c["sources"]):
        found = retrieval.search(conn, case["question"], embedder)
        if use_gemini and found["mode"] != "hybrid":
            sys.exit("Embedding gagal; hasil hybrid tidak bisa diukur. Cek API key dan kuota.")
        ids = [r["source_id"] for r in found["results"]]
        rows.append({"question": case["question"], "found": ids,
                     "ok": set(case["sources"]) <= set(ids),
                     "first": bool(ids) and ids[0] in case["sources"]})
    return {
        "mode": "hybrid" if use_gemini else "keyword",
        "cases": len(rows),
        "recall_at_3": sum(r["ok"] for r in rows) / len(rows),
        "top_1": sum(r["first"] for r in rows) / len(rows),
        "rows": rows,
    }


def run_answers(limit: int | None, pause: float) -> dict:
    """Lulus jika semua kata wajib ada dan sitasinya sesuai (kosong untuk yang tak terjawab)."""
    import chat

    client, conn, rows = gemini_client(), connect(), []
    chat.MAX_PER_DAY = chat.MAX_PER_SESSION_PER_HOUR = 10_000  # database sementara
    for case in CASES[:limit]:
        started = time.monotonic()
        result = chat.handle(conn, client, chat.new_session_id(), case["question"])
        seconds = round(time.monotonic() - started, 2)
        cited = [s["source_id"] for s in result["sources"]]
        words_ok = all(w.lower() in result["reply"].lower() for w in case["must"])
        cite_ok = set(case["sources"]) <= set(cited) if case["sources"] else not cited
        rows.append({"question": case["question"], "reply": result["reply"], "cited": cited,
                     "words_ok": words_ok, "citation_ok": cite_ok,
                     "ok": words_ok and cite_ok, "seconds": seconds})
        print("LULUS" if rows[-1]["ok"] else "GAGAL", f"{seconds:>6}s", case["question"])
        time.sleep(pause)  # menjaga batas request per menit
    latencies = sorted(r["seconds"] for r in rows)
    return {
        "mode": "answers",
        "cases": len(rows),
        "pass_rate": sum(r["ok"] for r in rows) / len(rows),
        "citation_accuracy": sum(r["citation_ok"] for r in rows) / len(rows),
        "median_seconds": latencies[len(latencies) // 2],
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("retrieval", "answers"))
    parser.add_argument("--gemini", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--pause", type=float, default=6.0)
    options = parser.parse_args()
    report = (
        run_retrieval(options.gemini)
        if options.kind == "retrieval"
        else run_answers(options.limit, options.pause)
    )
    summary = {k: v for k, v in report.items() if k != "rows"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    for row in report["rows"]:
        if not row["ok"]:
            print("  gagal:", row["question"], "->", row.get("cited", row.get("found")))
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    name = f"{datetime.now():%Y%m%d-%H%M%S}-{report['mode']}.json"
    (folder / name).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Disimpan:", folder / name)


if __name__ == "__main__":
    main()
