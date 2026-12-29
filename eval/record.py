"""Runs the real app on the golden questions and saves what it did. Scoring happens separately, so rules can change without asking again."""
import platform
import tempfile
import time
from pathlib import Path

from eval.common import RESULTS, fingerprint, questions, read, write


def record(fresh=False, with_answers=True):
    import settings
    settings.ANSWERS = Path(tempfile.mkdtemp()) / "answers.json"  # leave the reader's saved answers alone

    from fastapi.testclient import TestClient
    import main

    run = read(RESULTS / "run.json", {})
    if fresh or run.get("fingerprint") != fingerprint() or run.get("model") != main.service.model:
        run, recorded, answers = {"fingerprint": fingerprint(), "model": main.service.model, "computer": platform.processor(), "failures": []}, {}, {}
    else:
        recorded, answers = read(RESULTS / "retrieval.json", {}), read(RESULTS / "answers.json", {})
        run["failures"] = []

    with TestClient(main.app) as client:
        print("Loading reports and models", flush=True)
        while not main.service.reports or any(r["state"] not in ("ready", "error") for r in main.service.reports.values()):
            if not main.service.reports:
                raise SystemExit("Add the UBL March 2025 quarterly report in the app first.")
            time.sleep(1)
        loaded = [d["id"] for d in main.service.documents]
        if loaded != ["Quarterly Mar-2025"]:
            raise SystemExit(f"The golden answers are for the March 2025 quarterly report alone, but these are loaded: {', '.join(loaded)}")
        assistant = main.service.assistant()
        client.post("/api/quick", json={"question": "warm up"})
        assistant.evidence("warm up")

        for q in questions():
            if q["id"] in recorded:
                continue
            try:
                started = time.perf_counter()
                client.post("/api/quick", json={"question": q["question"], "basis": q["basis"]}).raise_for_status()
                quick = (time.perf_counter() - started) * 1000
                started = time.perf_counter()
                found = assistant.evidence(q["question"], q["basis"])
                recorded[q["id"]] = {"quick_ms": round(quick, 1), "search_s": round(time.perf_counter() - started, 2),
                                     "hits": [{"page": h["page"], "type": h["type"]} for h in found["hits"]],
                                     "figures_table": found["text"].partition("FIGURES [F]")[2].partition("YEAR-ON-YEAR")[0]}
                print(q["id"], "pages", " ".join(h["page"] for h in found["hits"]), f"{recorded[q['id']]['search_s']}s", flush=True)
            except Exception as error:
                run["failures"].append(f"{q['id']} search: {error}")
        write(RESULTS / "retrieval.json", recorded)
        write(RESULTS / "run.json", run)

        # Same basis together: the model can reuse the part of the evidence that has not changed.
        for q in sorted((q for q in questions() if q["generate"] and with_answers and q["id"] not in answers), key=lambda q: q["basis"], reverse=True):
            try:
                started, first = time.monotonic(), []
                result = assistant.ask(q["question"], basis=q["basis"], on_token=lambda _: first or first.append(time.monotonic() - started))
                answers[q["id"]] = {"id": q["id"], "question": q["question"], "answer": result["raw"], "evidence": result["evidence"],
                                    "first_token_s": round(first[0], 1), "seconds": round(time.monotonic() - started, 1)}
                write(RESULTS / "answers.json", answers)
                print(q["id"], f"answered in {answers[q['id']]['seconds']}s", flush=True)
            except Exception as error:
                run["failures"].append(f"{q['id']} answer: {error}")
                print(q["id"], "FAILED", error, flush=True)
        write(RESULTS / "run.json", run)
