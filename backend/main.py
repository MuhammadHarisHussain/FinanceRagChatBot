"""HTTP API for the UBL financial assistant. Interactive docs: http://localhost:8000/docs"""
import json
import queue
import re
import tempfile
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pymupdf
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.middleware.trustedhost import TrustedHostMiddleware

import settings
from service import Cancelled, Service

Basis = Literal["unconsolidated", "consolidated"]
service = Service()


@asynccontextmanager
async def lifespan(_):
    service.start()
    yield


app = FastAPI(title="UBL financial assistant", lifespan=lifespan)
# Only this computer may call the API, even if a web page elsewhere tries to.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


class Turn(BaseModel):
    question: str = Field(max_length=1000)
    answer: str = Field("", max_length=4000)


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    previous: str = Field("", max_length=1000)  # only used without a history
    history: list[Turn] = Field([], max_length=20)
    basis: Basis = "unconsolidated"
    fresh: bool = False


class WhatIf(BaseModel):
    item: Literal["operating expenses", "net mark-up income", "non-interest income", "fee income"]
    percent: float = Field(ge=-100, le=100)
    year: int
    basis: Basis = "unconsolidated"


class Model(BaseModel):
    name: str


def report_or_404(key):
    if key not in service.reports:
        raise HTTPException(404, "This report is no longer loaded.")
    return service.reports[key]


@app.get("/api/status")
def status():
    return service.status()


@app.put("/api/model")
def choose_model(model: Model):
    if model.name not in service.status()["installed_models"]:
        raise HTTPException(400, f"{model.name} is not installed. Run: ollama pull {model.name}")
    service.choose_model(model.name)
    return service.status()


@app.get("/api/reports")
def reports():
    return service.list_reports()


@app.post("/api/reports")
def upload(file: UploadFile):
    name = re.sub(r"[^\w .()-]", "_", Path(file.filename or "report.pdf").name).strip(" .") or "report.pdf"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files can be added.")
    data = file.file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, f"{name} is not a valid PDF.")
    path, number = settings.REPORTS / name, 2
    while path.exists() and path.read_bytes() != data:
        path, number = settings.REPORTS / f"{Path(name).stem} ({number}).pdf", number + 1
    existed = path.exists()
    path.write_bytes(data)
    report, new = service.add(path)
    if not new and not existed:
        path.unlink()
    if not new:
        raise HTTPException(409, f"This PDF is already loaded as {report['file']}.")
    return {"key": report["key"]}


@app.post("/api/reports/{key}/retry")
def retry(key: str):
    report_or_404(key)
    service.retry(key)
    return {"ok": True}


@app.delete("/api/reports/{key}")
def remove(key: str):
    report_or_404(key)
    try:
        service.remove(key)
    except ValueError as error:
        raise HTTPException(409, str(error))
    return {"ok": True}


@lru_cache(maxsize=48)
def render(path, page):
    match = re.fullmatch(r"(\d+)([LR]?)", page)
    with pymupdf.open(path) as pdf:
        if not match or not 1 <= int(match[1]) <= len(pdf):
            raise HTTPException(404, "There is no such page.")
        sheet = pdf[int(match[1]) - 1]
        box = pymupdf.Rect(sheet.rect)
        if match[2] == "L":
            box.x1 = box.width / 2
        elif match[2] == "R":
            box.x0 = box.width / 2
        return sheet.get_pixmap(clip=box, dpi=130).tobytes("png")


@app.get("/api/reports/{key}/pages/{page}.png")
def page_image(key: str, page: str):
    return Response(render(str(report_or_404(key)["path"]), page), media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/figures")
def figures(basis: Basis = "unconsolidated"):
    return service.figures(basis)


@app.post("/api/what-if")
def what_if(body: WhatIf):
    return service.what_if(body.basis, body.item, body.percent, body.year)


@app.post("/api/quick")
def quick(body: Question):
    """The figures a question asks about, and its saved answer if there is one. Does not use the language model."""
    try:
        return service.quick(body.question.strip(), body.previous, body.basis, [t.model_dump() for t in body.history])
    except ValueError as error:
        raise HTTPException(409, str(error))


@app.post("/api/ask")
def ask(body: Question):
    """Streams one JSON object per line: {"token": ...} while writing, then {"answer": ...} or {"error": ...}.
    {"waiting": true} keeps the connection open while the model reads the evidence."""
    try:
        service.assistant()
    except ValueError as error:
        raise HTTPException(409, str(error))
    lines, stopped = queue.Queue(), threading.Event()

    def on_token(piece):
        if stopped.is_set():
            raise Cancelled
        lines.put({"token": piece})

    def work():
        try:
            lines.put({"answer": service.ask(body.question.strip(), body.previous, body.basis, on_token, body.fresh, [t.model_dump() for t in body.history])})
        except Cancelled:
            pass
        except Exception as error:
            text = str(error)
            if "Connection" in type(error).__name__ or "Max retries" in text:
                text = "Ollama is not running. Start Ollama, then ask again."
            lines.put({"error": text})
        lines.put(None)

    def stream():
        try:
            while True:
                try:
                    line = lines.get(timeout=15)
                except queue.Empty:
                    line = {"waiting": True}
                if line is None:
                    break
                yield json.dumps(line, ensure_ascii=False) + "\n"
        finally:
            stopped.set()  # the reader pressed Stop or closed the page

    threading.Thread(target=work, daemon=True).start()
    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.post("/api/pdf")
def pdf(basis: Basis = "unconsolidated"):
    path = Path(tempfile.mkdtemp()) / "UBL_Financial_Report.pdf"
    try:
        service.pdf(path, basis)
    except ValueError as error:
        raise HTTPException(409, str(error))
    except Exception as error:
        raise HTTPException(503, f"The report could not be written. Check that Ollama is running. ({error})")
    return FileResponse(path, filename=path.name, media_type="application/pdf", background=BackgroundTask(path.unlink))


class Pages(StaticFiles):
    """Browsers must check for a newer page each time, or they keep showing the one from before an update."""
    def file_response(self, *args, **kwargs):
        reply = super().file_response(*args, **kwargs)
        reply.headers["Cache-Control"] = "no-cache"
        return reply


if settings.FRONTEND.exists():
    app.mount("/", Pages(directory=settings.FRONTEND, html=True), name="frontend")
