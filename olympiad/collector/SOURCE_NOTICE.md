# Dataset source

Questions and reference solutions are drawn from the official OlympiadBench dataset, `lscpku/OlympiadBench-official`, configuration `OE_TO_maths_en_COMP`, train split.

The exact viewer response is retained in `source/rows_0_11.json`. It was retrieved on 2026-10-08 from:

https://datasets-server.huggingface.co/rows?dataset=lscpku%2FOlympiadBench-official&config=OE_TO_maths_en_COMP&split=train&offset=0&length=12

Selected zero-based row indices: 0, 3, 7, 11 (IDs 1606, 1613, 1631, 1659). The retrieval request was not revision-pinned. Repository revision observed during selection: `9bd77f9aedd2f5c937f4b9ab9cc05a31d57a6f5b`; this does not establish that the viewer served that revision. Task metadata records the frozen response hash for reproducibility.

Reference answers and complete solutions stay in `tasks/answer_keys.json` for offline grading. Analyst-curated partial hints derive from those references and are transmitted only in the explicitly assisted protocol. Public task files and natural plans exclude answers and full reference solutions.

The dataset card declares Apache-2.0; its license is included. Original competition material may have separate rights. Selection sought standalone text completeness and reasoning variety, not measured model difficulty or favorable experimental outcomes.
