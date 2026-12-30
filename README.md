# UBL report desk

Ask questions about UBL's annual and interim reports, compare figures over the years, and see the exact page each answer comes from. Everything runs on your own computer.

- **Backend:** Python, FastAPI, Docling, SQLite, ChromaDB
- **Frontend:** React, already built, so Node.js is only needed if you change it
- **Language model:** Qwen3 through Ollama

## What to install

| Program | Why |
|---|---|
| [Python 3.12](https://www.python.org/downloads/) (3.11 and 3.13 also work) | Runs the backend. On Windows, tick **Add Python to PATH** |
| [Ollama](https://ollama.com/download) | Runs the language model |
| [Node.js](https://nodejs.org) (optional) | Only for changing the frontend |

## Models

`setup` downloads all of these for you.

| Model | Job | Size | Runs on |
|---|---|---|---|
| `qwen3:4b-instruct` | Writes the answers | 2.5 GB | Graphics card |
| `BAAI/bge-m3` | Finds passages | about 2.3 GB | Processor |
| `BAAI/bge-reranker-v2-m3` | Puts the best passages first | about 2.3 GB | Processor |
| Docling layout, table and OCR models | Read the PDFs | a few hundred MB | Graphics card or processor |

Allow about 20 GB of free disk space and 16 GB of memory.

**Which Qwen?** The 4B model fits a 6 GB card such as a GTX 1660. If you have 8 GB or more, `qwen3:8b` (5.2 GB) reasons better. It also runs on 6 GB, but part of it moves to the processor and answers are slower. Install it with `ollama pull qwen3:8b`, then choose it on the Reports page. Do not use the plain `qwen3:4b` tag: it is a "thinking" version that writes long hidden reasoning first.

## Faster answers with Gemini (optional)

Without a graphics card, an online model is much faster than Qwen. Get a key at https://aistudio.google.com/apikey, put it after `GEMINI_API_KEY=` in `.env`, and restart the app. If the first Gemini model is busy, a lighter one is tried. If neither can answer, Qwen writes the answer instead, and the page says so. Remove the key, or choose Qwen on the Reports page, to go back.

- **What is sent to Google:** the question, the figures it needs and up to five report passages. The PDFs, the search and all calculations stay on your computer.
- **On the free tier, Google may use what is sent to improve its products.** Use it for published reports only, not internal documents.
- **Keep the key private.** `.env` is not uploaded to GitHub. Do not put the key in `.env.example`.

## Start

**Windows**
1. Extract the zip to a short path such as `C:\ubl`.
2. Double-click `setup.bat`. This is needed once and downloads several GB.
3. Double-click `start.bat`. The app opens at http://localhost:8000.

**Linux or macOS** (macOS is untested)**:** run `./setup.sh` once, then `./start.sh`.

Then open **Reports** and add your PDFs.

## Asking questions

- **Figures come first.** The app picks the figures a question asks about and shows them at once, with the change and the page. This does not use the language model.
- **Years:** without a year, the text search uses the newest annual report and any later one. Name a year, a range such as 2022 to 2025, or ask about a trend to search the others.
- **The summary** starts by itself after the figures. The page shows "Analyzing" until the language model has finished it. This is the slow part. You can ask several questions: their summaries are written one after another while the page stays open.
- **Every answer is checked** by fixed rules before it is shown. A warning appears if a number is not in the evidence, belongs to another period, item or unit, moves the other way, or is not in the source cited. The rules look for clear contradictions, so no warning does not prove an answer right.
- **Naming a quarter, half or full year** limits the text search to the reports for that period.
- **Follow-up questions** use the conversation, for example "And in 2024?", "Why?" or "Explain the second point". Gemini first writes the follow-up out as a complete question, which the page shows as "Understood as". This sends the last questions and answers to Google and takes one more short request. Without Gemini, fixed rules carry over the subject, the years and the choice of bank or group. Figures always come from the reports, never from an earlier answer.
- **Conversations** are listed in a sidebar on the Ask page: open, start or search them there, and use the ⋯ menu to pin, rename, archive, delete or mark one as unread. They are kept in your browser on this computer, so another browser has its own list.
- **Finished answers are saved** in `data/answers.json` and shown at once the next time. They are cleared when a report is added or removed.

**Remove** on the Reports page keeps what Docling read in `data/cache`, so adding the same PDF again skips the slow reading. The search index is built again. To erase a report completely, also delete its `.json` files there.

## Skip the slow part: reuse your Colab results

Docling is slow without a strong graphics card. If you already read the PDFs in the Colab notebook, bring the results over:

1. In Colab, download the PDFs from `reports` and the `.json` files from `cache`. They are inside `ubl_data`, or `MyDrive/ubl_rag` if you used Drive.
2. Copy the PDFs into `data/reports` and the `.json` files into `data/cache`.
3. Start the app. The reports load without Docling.

This works for reports that were read in full, without the `ONLY` setting, from exactly the same PDF file.

## Faster Docling with an NVIDIA card (optional)

On Windows, the standard install uses the processor. To use the graphics card, choose *Pip* and a CUDA version at https://pytorch.org/get-started/locally/, and run the command it shows with the app's own Python, for example:

```
backend\.venv\Scripts\python -m pip install --force-reinstall torch torchvision --index-url <address from that page>
```

If Docling runs out of graphics memory, set `DOCLING_DEVICE=cpu` in `.env`.

## Evaluation

The app is scored in four steps against a golden set of 31 questions and 136 printed figures from the March 2025 quarterly report.

| Step | Folder | What it measures |
|---|---|---|
| 1 Component | `eval/component` | Retriever: recall, precision. Generator: faithfulness, grounding, citation. Also figure extraction |
| 2 Pipeline | `eval/pipeline` | User, retriever and generator together: context relevance, faithfulness, answer relevance, accuracy |
| 3 Application | `eval/application` | Instant figures, waiting time, errors |
| 4 Regression | `eval/regression` | Fails if a quality score falls more than 2 points below the accepted baseline |

Run from the project folder, with the app closed and only that report loaded:

```
backend\.venv\Scripts\python -m eval record    ask the questions (slow; continues where it stopped)
backend\.venv\Scripts\python -m eval score     score and compare with the baseline (seconds)
backend\.venv\Scripts\python -m eval accept    make the current scores the baseline
backend\.venv\Scripts\python golden\verify.py  check the golden set against the PDF itself
```

The scorecard is saved in `eval/results/scorecard.md`. All 29 answerable questions test the search; 12 questions, two of them unanswerable, are also put to the language model.

**An answer counts as correct** only if it states every expected figure and point, contains no number missing from the evidence, gives no figure for the wrong period, item or unit, and names no wrong direction (such as "rose" for a figure that fell). For the two unanswerable questions, it must refuse. These are fixed rules, not a second language model. They do not judge other reasoning, so also read a sample of the answers.

**CI:** `.github/workflows/eval.yml` runs on GitHub for each push. It runs the tests, checks extraction and instant figures live, and re-scores the recorded answers. It does not run the search or language models. After changing search, prompts or models, run `record` on your computer and commit `eval/results`.

### 100 questions on the annual reports

`golden/annual_questions.json` holds 100 questions on the 2022 to 2025 annual reports, each with its expected answer, the printed figures behind it and their pages.

| Questions | Number |
|---|---|
| Figures for 2025 | 14 |
| Figures for earlier years | 14 |
| Group (consolidated) figures | 8 |
| Calculations, such as ratios and growth | 14 |
| Comparisons and trends | 8 |
| What-ifs | 6 |
| Text and notes | 14 |
| Judgement | 6 |
| Follow-ups in a conversation | 8 |
| Questions the reports cannot answer | 8 |

Start the app with exactly those four annual reports, then run from the project folder:

```
backend\.venv\Scripts\python -m eval.annual ask       put the questions to the app, then score
backend\.venv\Scripts\python -m eval.annual score     score the saved answers again (seconds)
backend\.venv\Scripts\python -m eval.annual verify    check the expected answers against the PDFs
```

`ask` takes about an hour and at least 108 online requests. It saves each answer and continues where it stopped. After changing the app, use `ask --fresh`; add `--only A01 G05` to ask just those. If the app does not run on port 8000, add `--url http://127.0.0.1:8001`. The result is in `eval/results/annual_scorecard.md`.

An answer is correct only if it gives every expected figure and point, and the app's own checks find no unsupported number, wrong label or wrong direction. For the eight unanswerable questions it must refuse. The rules do not judge other reasoning, so also read a sample of the answers.

### Annual report 2025

A separate, older evaluation covers the annual report. Add the UBL Annual Report 2025, wait until it is ready, close the app, then run:

```
cd backend
.venv\Scripts\python evaluate.py        (Windows)
.venv/bin/python evaluate.py            (Linux, macOS)
```

It scores extraction, calculation, retrieval and answers, and saves `data/evaluation.xlsx`.

## Change the frontend

```
cd frontend
npm install
npm run dev       pages at http://localhost:5173, with the backend running as well
npm run build     updates the version that start.bat serves
```

| File | Contains |
|---|---|
| `frontend/src/Ask.jsx` | Chat, citations, evidence, JSON view |
| `frontend/src/Figures.jsx` | Figures by year, charts, what-if, signals |
| `frontend/src/Reports.jsx` | Uploads, progress, model choice |
| `frontend/src/PageView.jsx` | The report page beside an answer |
| `backend/ubl_rag.py` | Extraction, figures, ratios, search, prompts |
| `backend/checks.py` | Checks each answer: period, item, unit, direction and citations |
| `backend/service.py` | Loads reports and models, runs jobs |
| `backend/test_quick.py` | Tests: `.venv\Scripts\python -m unittest test_quick` in `backend` |
| `backend/main.py` | HTTP API, documented at http://localhost:8000/docs |

## If something goes wrong

| Problem | Fix |
|---|---|
| "Ollama is not running" | Start the Ollama app |
| "The language model is missing" | Run the `ollama pull` command shown in the app |
| A report says "Needs attention" | Press **Try again**. Pages already read are kept |
| Accounting-check warnings on a report | A figure was missed or misread. Compare it with the PDF page before using it |
| Summaries are very slow | Without a graphics card they can take 15 minutes or more. Use `qwen3:4b-instruct`, and lower `RERANK_POOL` in `.env` |
| Port 8000 is in use | Close the other program, or change `8000` in the start file |

Your PDFs and everything read from them stay in the `data` folder. The app accepts connections from this computer only.
The answers explain published reports. They are not investment advice.
