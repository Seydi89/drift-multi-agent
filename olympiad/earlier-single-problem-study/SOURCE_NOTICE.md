# Dataset attribution and provenance

The included question, answer and reference solution are drawn from:

He et al. (2024), *OlympiadBench: A Challenging Benchmark for Promoting AGI with
Olympiad-Level Bilingual Multimodal Scientific Problems*, ACL 2024.
https://aclanthology.org/2024.acl-long.211/

Official dataset: https://huggingface.co/datasets/lscpku/OlympiadBench-official
Configuration `OE_TO_maths_en_COMP`, split `train`, row 0, original id 1606.
Retrieved 2026-10-08 via the Hugging Face dataset viewer rows API. Text was copied
without changing the mathematical problem. Each task file under `source/task/` records source metadata
and the SHA-256 of the downloaded rows response. The recorded repository revision
was observed at retrieval; the viewer endpoint itself was not revision-pinned.
The two delivered task files under `source/task/` preserve the exact selected content for this experiment.

The official dataset card declares Apache-2.0:
https://huggingface.co/datasets/lscpku/OlympiadBench-official/blob/main/README.md
A copy of the Apache License 2.0 is in `DATASET_LICENSE.txt`.
Original competition materials may have their own attribution/rights; this notice
records the dataset's stated license and does not assert ownership of those materials.

The source answer key is included only for post-hoc evidence checking. It was not exposed to agents or included in embedding construction. The two original user-supplied batch archives are retained under `source/`; their hashes appear in `data/corpus.json`.
