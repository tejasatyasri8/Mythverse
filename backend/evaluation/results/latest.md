HyDE model used for HyDE rows: qwen/qwen3.8-27b

| Config | Recall@1 | Recall@3 | Recall@5 | Recall@10 | Recall@100 | MRR |
|---|---|---|---|---|---|---|
| dense | 21.0% | 32.0% | 47.0% | 56.0% | 88.0% | 0.316 |
| hyde [qwen/qwen3.8-27b] | 29.0% | 39.0% | 43.0% | 56.0% | 76.0% | 0.370 |
| hybrid | 18.0% | 37.0% | 42.0% | 57.0% | 85.0% | 0.302 |
| hybrid+hyde [qwen/qwen3.8-27b] | 24.0% | 44.0% | 49.0% | 61.0% | 80.0% | 0.362 |
| dense+rerank | 21.0% | 33.0% | 40.0% | 52.0% | 88.0% | 0.311 |
| hybrid+rerank | 19.0% | 30.0% | 40.0% | 58.0% | 85.0% | 0.297 |
