"""Keeps the reports, figures, search index and models together. main.py only exposes this over HTTP."""
import hashlib
import json
import queue
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

import settings
from ubl_rag import (SYSTEM, Assistant, Figures, Retriever, analyse, classify, extract, figures_table, find_figures, follows_up, gemini,
                     OnlineError, make_converter, ollama, question_basis, quick_figures, report_key, scenario, signals)


class Cancelled(Exception):
    pass


def load_search_models():
    """BGE-M3 finds passages; the reranker puts the best ones first."""
    from sentence_transformers import CrossEncoder, SentenceTransformer

    embedder = SentenceTransformer(settings.EMBED_MODEL, device=settings.SEARCH_DEVICE)
    embedder.max_seq_length = 1024
    ranker = CrossEncoder(settings.RERANK_MODEL, device=settings.SEARCH_DEVICE, max_length=512)
    return (lambda texts: embedder.encode(texts, batch_size=8, normalize_embeddings=True, show_progress_bar=False).tolist(),
            lambda pairs: ranker.predict(pairs, batch_size=8, show_progress_bar=False).tolist())


class SavedAnswers:
    """Finished answers in one JSON file, oldest first."""
    def __init__(self, path, limit=200):
        self.path, self.limit, self.lock = Path(path), limit, threading.Lock()
        try:
            self.items = dict(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.items = {}  # none yet, or unreadable: answers can always be written again

    def get(self, key):
        return self.items.get(key)

    def put(self, key, answer):
        with self.lock:
            self.items.pop(key, None)
            self.items = dict([*self.items.items(), (key, answer)][-self.limit:])
            self._write()

    def clear(self):
        with self.lock:
            self.items = {}
            self.path.unlink(missing_ok=True)

    def _write(self):
        part = self.path.with_suffix(".tmp")
        part.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
        part.replace(self.path)


class Service:
    def __init__(self, load_models=load_search_models, converter=None, llm=None):
        for folder in (settings.REPORTS, settings.CACHE):
            folder.mkdir(parents=True, exist_ok=True)
        self.load_models = load_models
        self.converter = converter or (lambda: make_converter(settings.DOCLING_DEVICE))
        self.online = settings.GEMINI_MODEL if settings.GEMINI_API_KEY else ""
        self.model = self.online or settings.LLM_MODEL
        self.local_model = settings.LLM_MODEL  # also writes the answer when the online model cannot
        self.local = ollama(lambda: self.local_model, settings.OLLAMA_URL, settings.LLM_CONTEXT)
        names = dict.fromkeys(m for m in (self.online, settings.GEMINI_BACKUP_MODEL) if m) if self.online else ()
        self.remotes = [(name, gemini(settings.GEMINI_API_KEY, name)) for name in names]
        self.paused = {}  # online model: when to try it again after it was busy
        self.writer = {"model": self.model, "problem": ""}  # who wrote the last answer, and why not the online model
        self.llm = llm or self._write
        self.reports = {}          # key -> {key, file, path, state, done, total, error, warnings, info, data, figures}
        self.lock = threading.RLock()
        self.answering = threading.Lock()   # one answer at a time: there is one language model
        self.models_ready = threading.Event()
        self.models_error = ""
        self.embed = self.rerank = self.retriever = None
        self.store, self.documents = Figures(), []
        self.jobs = queue.Queue()
        self.saved = SavedAnswers(settings.ANSWERS)

    def _write(self, system, prompt, on_token=None):
        problem = ""
        remotes = self.remotes if self.model == self.online else []
        # Leave out a model that failed in the last minutes, unless all did
        for name, remote in [r for r in remotes if self.paused.get(r[0], 0) < time.monotonic()] or remotes:
            try:
                text = remote(system, prompt, on_token)
                self.writer = {"model": name, "problem": ""}
                return text
            except OnlineError as error:
                self.paused[name] = time.monotonic() + 300
                problem = problem or str(error)
        try:
            text = self.local(system, prompt, on_token)
        except (requests.RequestException, RuntimeError):
            if problem:
                raise RuntimeError(f"Gemini did not answer ({problem}), and the model on this computer is not available. Start Ollama, or try again later.") from None
            raise
        self.writer = {"model": self.local_model, "problem": problem}
        return text

    def choose_model(self, name):
        self.model = name
        if name != self.online:
            self.local_model = name

    # ---------- start-up and background work ----------
    def start(self):
        for path in sorted(settings.REPORTS.glob("*.pdf")):
            self.add(path)
        threading.Thread(target=self._work, daemon=True).start()

    def add(self, path):
        key = report_key(path)
        with self.lock:
            if key in self.reports:
                return self.reports[key], False
            report = {"key": key, "file": path.name, "path": path, "state": "queued", "done": 0, "total": 0,
                      "error": "", "warnings": [], "info": None, "data": None, "figures": []}
            self.reports[key] = report
        self.jobs.put(key)
        return report, True

    def _work(self):
        # Reports that were already read come back at once, before the search models load.
        waiting = []
        while not self.jobs.empty():
            waiting.append(self.jobs.get())
        for key in waiting:
            if (settings.CACHE / f"{key}.json").exists():
                self._read(key)
        self._load_models()
        for key in waiting:
            self.jobs.put(key)
        while True:
            key = self.jobs.get()
            report = self.reports.get(key)
            if not report:
                continue
            if report["data"] is None and report["state"] != "error":
                self._read(key)
            if report["data"] is not None:
                self._index(report)

    def _load_models(self):
        try:
            self.embed, self.rerank = self.load_models()
            self.retriever = Retriever(settings.INDEX, self.embed, self.rerank, pool=settings.RERANK_POOL)
            self.models_error = ""
        except Exception as error:
            self.models_error = f"The search models could not be loaded: {error}"
        self.models_ready.set()

    def _read(self, key):
        report = self.reports[key]
        try:
            report.update(state="reading", error="")
            data = extract(report["path"], settings.CACHE, self.converter,
                           progress=lambda done, total: report.update(done=done, total=total))
            if data["failed"]:
                raise RuntimeError(f"Docling could not read some page groups: {data['failed']}. Try again to redo only those pages.")
            info, figures, warnings = find_figures(data)
            info["file"] = report["file"]
            twin = next((r for r in self.reports.values() if r["info"] and r["info"]["id"] == info["id"] and r is not report), None)
            if twin:
                raise RuntimeError(f"This covers the same period as {twin['file']}. Remove one of them.")
            report.update(data=data, info=info, figures=figures, warnings=warnings, state="indexing")
            self._rebuild()
        except Exception as error:
            report.update(state="error", error=str(error))

    def _index(self, report):
        if not self.retriever:
            report.update(state="error", error=self.models_error)
            return
        try:
            report["state"] = "indexing"
            if self.retriever.add(report["data"], report["info"]):
                self.saved.clear()  # a new report can change every answer
            report["state"] = "ready"
        except Exception as error:
            report.update(state="error", error=f"The text could not be indexed: {error}")

    def _rebuild(self):
        """Figures are quick to rebuild, so they are never edited in place."""
        with self.lock:
            store, documents = Figures(), []
            for report in sorted((r for r in self.reports.values() if r["info"]), key=lambda r: (r["info"]["year"], r["info"]["month"])):
                store.add(report["info"], report["figures"])
                documents.append(report["info"])
            self.store, self.documents = store, documents

    def retry(self, key):
        report = self.reports[key]
        if report["state"] == "error":
            if not self.retriever:
                self._load_models()
            report.update(state="queued", error="")
            self.jobs.put(key)

    def remove(self, key):
        report = self.reports[key]
        if report["state"] in ("reading", "indexing"):
            raise ValueError("This report is being processed. Remove it when that has finished.")
        with self.lock:
            del self.reports[key]
        if self.retriever:
            self.retriever.remove(key)
        # What Docling read (*.json) stays, so adding the same PDF again skips the slow reading.
        for path in [report["path"], settings.CACHE / f"{key}.pdf"]:
            Path(path).unlink(missing_ok=True)
        self.saved.clear()
        self._rebuild()

    # ---------- what the pages show ----------
    def status(self):
        try:
            tags = requests.get(f"{settings.OLLAMA_URL}/api/tags", timeout=2).json()
            running, installed = True, sorted(m["name"] for m in tags["models"])
        except Exception:
            running, installed = False, []
        online = bool(self.online) and self.model == self.online
        return {"ollama": running, "installed_models": ([self.online] if self.online else []) + installed, "model": self.model, "online": online,
                "model_installed": online or self.model in installed or f"{self.model}:latest" in installed,
                "search_ready": self.retriever is not None, "search_error": self.models_error,
                "reports_ready": sum(r["state"] == "ready" for r in self.reports.values())}

    def list_reports(self):
        with self.lock:
            return [{"key": r["key"], "file": r["file"], "state": r["state"], "done": r["done"], "total": r["total"],
                     "error": r["error"], "warnings": r["warnings"], "name": r["info"]["id"] if r["info"] else None,
                     "figures": len(r["figures"]), "pages": [f"{p['sheet']}{p['side']}" for p in r["data"]["pages"]] if r["data"] else []}
                    for r in sorted(self.reports.values(), key=lambda r: (r["info"] or {}).get("year", 0) * 100 + (r["info"] or {}).get("month", 0), reverse=True)]

    def places(self, source):
        """'Annual Dec-2025 p.44L; ...' -> links the page viewer can open."""
        keys = {r["info"]["id"]: r["key"] for r in self.reports.values() if r["info"]}
        found = [re.match(r"(.+) p\.(\S+)$", part) for part in source.split("; ") if part]
        return [{"report": m[1], "page": m[2], "key": keys.get(m[1])} for m in found if m]

    def _row(self, row):
        year, month, months = row["order"]
        return {"name": row["name"], "period": row["period"], "year": year, "month": month, "months": months, "value": row["value"],
                "text": row["text"], "note": row["note"], "sources": self.places(row["source"])}

    def figures(self, basis):
        rows = analyse(self.store, basis)
        return {"rows": [self._row(r) for r in rows], "signals": [{**s, "sources": self.places(s["source"])} for s in signals(rows)]}

    def what_if(self, basis, item, percent, year):
        way = "increase" if percent >= 0 else "decrease"
        rows = scenario(f"what if {item} {way} by {abs(percent)}% in {year}", analyse(self.store, basis))
        return [self._row(r) for r in rows]

    # ---------- answers ----------
    def assistant(self):
        if not self.documents or not any(r["state"] == "ready" for r in self.reports.values()):
            raise ValueError("No report is ready yet. Add one on the Reports page and wait until it is ready.")
        return Assistant(self.store, self.retriever, self.llm, self.documents)

    def _saved_key(self, question, previous, basis):
        """Changes with anything that could change the answer, so an outdated answer is never shown."""
        plain = lambda text: re.sub(r"\s+", " ", text).strip(" ?.!").lower()
        ready = sorted(key for key, r in self.reports.items() if r["state"] == "ready")
        parts = ["checks 1", plain(question), plain(previous), basis, self.model, ready, SYSTEM, figures_table(analyse(self.store, basis))]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def quick(self, question, previous="", basis=None):
        """What can be shown at once, without the language model: the figures, and the answer if it was written before."""
        self.assistant()  # raises if no report is ready
        previous, basis = previous if follows_up(question) else "", question_basis(question, basis)
        found = quick_figures(question, analyse(self.store, basis), previous)
        row = lambda r: self._row(r) if r else None
        return {"basis": basis, "category": classify(question)[0], "notes": found["notes"],
                "items": [{"now": row(i["now"]), "before": row(i["before"]), "change": i["change"]} for i in found["items"]],
                "saved": self.saved.get(self._saved_key(question, previous, basis))}

    def ask(self, question, previous="", basis=None, on_token=None, fresh=False):
        """`fresh` writes the answer again even if it was saved."""
        assistant = self.assistant()
        previous, basis = previous if follows_up(question) else "", question_basis(question, basis)
        key = self._saved_key(question, previous, basis)
        if not fresh and self.saved.get(key):
            return self.saved.get(key)
        with self.answering:
            if on_token:
                on_token("")  # raises Cancelled if the reader left while another answer was being written
            started = time.monotonic()
            result = assistant.ask(question, previous, basis, on_token)
        answer = json.loads(Assistant.to_json(result))
        answer.update(written_by=self.writer["model"], online_problem=self.writer["problem"], written_at=datetime.now().astimezone().isoformat(timespec="seconds"), seconds=round(time.monotonic() - started))
        for figure, row in zip(answer["figures"], result["figures"]):
            figure["sources"] = self.places(row["source"])
        keys = {r["info"]["id"]: r["key"] for r in self.reports.values() if r["info"]}
        for passage, hit in zip(answer["passages"], result["hits"]):
            passage.update(key=keys.get(hit["doc"]), text=hit["text"])
        # Not saved if the reports or model changed meanwhile, or if the online model failed: it can try again next time
        if key == self._saved_key(question, previous, basis) and not answer["online_problem"]:
            self.saved.put(key, answer)
        return answer

    def pdf(self, path, basis):
        assistant = self.assistant()
        with self.answering:
            return assistant.report(path, basis)
