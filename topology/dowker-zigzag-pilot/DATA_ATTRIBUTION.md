# Data provenance

Original records: Mert Cemri et al., *Why Do Multi-Agent LLM Systems Fail?*, NeurIPS 2025. https://huggingface.co/datasets/mcemri/MAST-Data ; https://github.com/multi-agent-systems-failure-taxonomy/MAST . CC BY 4.0: https://creativecommons.org/licenses/by/4.0/ . Retrieved 2026-10-05.

The selected MetaGPT/ProgramDev Checkers and Sudoku records are included without modifying their stored record contents. Each authored branch retains its first three agent messages after boundary-whitespace trimming, then substitutes a new continuation. The conversations, provisional labels and data edit log were frozen before topology was measured. Alternative continuations and annotations are assistant-authored modifications supplied under CC BY 4.0, not endorsed by the original authors.

Draft semantic incidence annotations were added for this implementation and frozen separately in `design_freeze.json`, before their topology was computed. They have not been independently validated. No original MAST failure annotation is used as our drift ground truth.
