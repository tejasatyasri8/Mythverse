HyDE model used for HyDE rows: qwen/qwen3.8-27b

| Config | Recall@1 | Recall@3 | Recall@5 | Recall@10 | Recall@100 | MRR |
|---|---|---|---|---|---|---|
| dense | 21.0% | 32.0% | 47.0% | 56.0% | 88.0% | 0.316 |
| hyde [qwen/qwen3.8-27b] | 30.0% | 40.0% | 47.0% | 59.0% | 79.0% | 0.385 |
| hybrid | 18.0% | 38.0% | 43.0% | 57.0% | 85.0% | 0.303 |
| hybrid+hyde [qwen/qwen3.8-27b] | 26.0% | 44.0% | 51.0% | 62.0% | 82.0% | 0.378 |
| dense+rerank | 21.0% | 33.0% | 40.0% | 52.0% | 88.0% | 0.311 |
| hybrid+rerank | 19.0% | 30.0% | 40.0% | 58.0% | 85.0% | 0.297 |
