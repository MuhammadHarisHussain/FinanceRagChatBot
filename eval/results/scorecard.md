# Evaluation scorecard

Model: gemini-3.5-flash-lite. Report: UBL Quarterly March 2025.

## 1 Component: extraction

| Metric | Result | Target | Status | Measured on |
|---|---|---|---|---|
| Key figures correct | 100.0% | 100.0% | met | 136 |
| Key figures traced to the right page | 100.0% | 100.0% | met | 136 |

## 1 Component: retriever

| Metric | Result | Target | Status | Measured on |
|---|---|---|---|---|
| Recall@6 | 89.1% | 80.0% | met | 29 |
| Precision@6 | 44.1% | 30.0% | met | 29 |
| Hit@6 (a correct page was found) | 100.0% | 90.0% | met | 29 |
| Hit@6, text questions only | 100.0% | 90.0% | met | 16 |
| Mean reciprocal rank | 95.4% | 70.0% | met | 29 |

## 1 Component: generator

| Metric | Result | Target | Status | Measured on |
|---|---|---|---|---|
| Faithfulness (numbers and directions supported) | 100.0% | 99.0% | met | 71 |
| Grounding (numbers found in the cited source) | 91.7% | 95.0% | below target | 24 |
| Citation (statements with a valid citation) | 88.2% | 90.0% | below target | 34 |

## 2 Pipeline

| Metric | Result | Target | Status | Measured on |
|---|---|---|---|---|
| Context relevance (evidence holds the answer) | 100.0% | 95.0% | met | 29 |
| Faithfulness (answer keeps to the evidence) | 100.0% | 99.0% | met | 71 |
| Answer relevance (what was asked is given) | 100.0% | 95.0% | met | 18 |
| Unanswerable questions refused | 100.0% | 100.0% | met | 2 |
| ACCURACY: answers fully correct | 100.0% | 90.0% | met | 12 |

## 3 Application

| Metric | Result | Target | Status | Measured on |
|---|---|---|---|---|
| Instant figures correct | 100.0% | 100.0% | met | 13 |
| Requests without an error | 100.0% | 100.0% | met | 43 |
| Instant figures, median | 12 ms | 300 ms | met | 31 |
| Instant figures, 95th percentile | 21 ms | 1000 ms | met | 31 |
| Search, median | 33.6 s | 10.0 s | below target | 31 |
| Written answer, first word, median | 32.3 s | 60.0 s | met | 12 |
| Written answer, complete, median | 32.7 s | 120.0 s | met | 12 |
| Written answer, complete, slowest | 51.5 s | 300.0 s | met | 12 |
