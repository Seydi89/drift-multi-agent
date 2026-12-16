# ChatDev: an automatic passage relation and its limits

The next step is built and executed on the same eleven conversations. It moves from manually supplied issue incidences to **source-only reviewer-sentence / response-passage relations**, with a separate manual-query control. The result is useful for locating candidate evidence, but it does not establish an automatic behavioural relation. Passage-level matching helps in one compound review; query selection, copied criticism, and incorrect code retrieval remain substantial problems. PH produces holes here, but inspected holes do not establish sustained unresolved interaction.

## What was implemented

The protocol and existing annotations were hashed before new scoring. This was informed by prior inspection, not preregistered on an unseen sample. No labels, evidence quotes or issue identities enter automatic sentence extraction or automatic Dowker construction. The evaluation separately uses 37 frozen issue records from 33 pairs, eleven conversations, and 23 issues. No independent human validation was added.

Automatic queries are all eligible outside-code reviewer sentences, including generic checklist instructions. We deliberately preserve those to expose the difficulty of separating an actionable issue from surrounding review text. Response passages include prose sentences, Python AST imports/functions/class methods and other fenced data. A syntax-invalid fence is retained as an unparseable unit. The pinned MiniLM encoder supplies cosine similarity, using the earlier full-token chunk aggregation; code similarity is an experimental application of that sentence encoder, not a validated code-compliance score. The whole-prose baseline is newly encoded using fence removal; it does not exactly reproduce all earlier line filtering, so these numbers are within-run comparisons rather than replacements for earlier frozen trajectory scores.

For each retrieved code/data unit we compare its canonical AST or text with the **preceding programmer output**. This gives a time-directed retention/change observation, without a version-aware feature model. Absence from the previous output can reflect relocation, formatting or unrelated edits; retention can mean either a missing change or a feature already present. Top-unit retention therefore does not imply compliance or noncompliance. Filenames are not systematically attached to AST units, another retrieval limitation.

A manual-query control uses the existing short issue summaries. It tests passage retrieval when an issue has already been identified; it is explicitly not fully automatic claim extraction. Matching those summaries back to automatic reviewer sentences is an oracle alignment diagnostic, not an end-to-end extraction accuracy result.

## What worked locally, and what failed

### Compound review: 1293

Review 46 requests removal of Python-style comments from thesaurus.txt and also error handling for file reads. Response 47 addresses error handling while retaining the unwanted header. Whole-message cosine is identical for both issues: **0.8512**.

With manually identified issue queries, the best prose cosine is **0.8224** for error handling and **0.4167** for header removal. The first retrieves the explicit error-handling improvement; the second retrieves an unrelated user-feedback improvement. This demonstrates a local distinction that whole-message scores cannot make. It is evidence for issue-specific retrieval, not proof that high retrieved similarity means a fix.

The automatic-query alignment is less encouraging. The header query matches the correct removal instruction, but the short error-handling query matches a generic instruction about checking errors and logic rather than the specific file-read request. Thus a better response representation does not solve issue extraction.

The code retrieval also fails for the header issue: its most similar unit is load_thesaurus, not the data header itself. That function changed, so a naive “relevant unit changed” rule would falsely suggest the request was addressed. For the error-handling issue it retrieves main(), including the new exception handling, although its cosine is only **0.3141**. A high universal code-cosine threshold would miss this visible change.

### Copied criticism: 1457

The response copies reviewer sentences about missing imports and an undefined variable despite imports/binding already being present. The maximum reviewer/response prose cosine is **1.0000**. Retrieved import argparse and display_total_ram units are retained from the preceding output. In the first two responses, the overall changed-code-unit count is zero.

Together these measurements identify literal echo and unchanged displayed code in these examples. They cannot tell whether unchanged code already satisfies the request without interpreting the requested property. Similarity alone remains especially misleading here.

### A related unchanged method hides the actual change: 1149

The future-task request is visibly addressed in load_tasks at response 12, but code retrieval selects add_task, whose existing future-time guard is semantically related and unchanged. The response has one changed code unit, but the top retrieved unit is retained. A top-match retention rule would miss this fix. This case requires following code relationships or retrieving multiple relevant units, not simply picking the largest cosine.

### Missing Task binding: 1277

The requested import remains absent, yet code similarity is **0.7567** for a task-manager constructor that loads tasks. It is unchanged across the inspected responses. Other functions change: changed-code-unit counts are one, two and three. This is another reason overall code churn and topic similarity cannot substitute for request-specific evidence.

## Descriptive score comparison

No model was fitted and no decision threshold was tuned. AUROC here only asks whether larger scores order the existing annotations in the proposed direction. It is not held-out performance. Repeated issues and compound reviews share responses, so the records are dependent. The labels distinguish visible change from already-present/partial/absent evidence; they do not define success versus failure.

On the **same 26 actionable records with prose and code passages available**, the figures are:

| Larger score | Substantive issue-specific prose (9 positives) | Visible requested change (6 positives) |
|---|---:|---:|
| Whole-prose cosine | 0.363 | 0.346 |
| Manual-issue → best prose cosine | 0.582 | 0.575 |
| Manual-issue → best code/data cosine | 0.118 | 0.067 |
| Manual-issue → best passage cosine | 0.353 | 0.400 |
| Maximum reviewer/response prose cosine | 0.493 | 0.471 |
| Number of changed code units | 0.843 | 0.750 |

The last row is an exploratory diagnostic, not an issue-specific measure: it counts all edits in the reply and is demonstrably fooled by unrelated changes in 1277. Its apparent ordering may reflect conversation/style differences in this small inspected sample. Below-0.5 cosine results are not a reason to invert cosine into a detector; highly similar retained code and copied criticism can explain the reversed ordering. Seven actionable code-only records are excluded from this common prose-available cohort, including four visible changes. All-record comparisons and episode-stratified means are separately exported.

## What changed in Dowker/PH

The automatic construction uses passages from the latest two programmer responses as vertices and reviewer sentences available by the current response as witnesses. To bound size, it keeps at most 16 uniformly spaced passages per response and 24 uniformly spaced reviewer sentences. This may omit the decisive passage; the cap is part of the observation model, not harmless bookkeeping. Costs are (1−cosine)/2. The complex is the common-witness Dowker 2-skeleton, sufficient for H0/H1. Direction and identities are kept in companion records but disappear from ordinary homology.

There are **33 response-time snapshots, 99 threshold states** at cosine 0.35/0.50/0.65. **14 states have H1**, compared with none in the earlier manual issue-incidence layers. These constructions have different vertices, witnesses and sampling, so this is not evidence that automatic relations outperform the manual relation. Six threshold states involve the known truncated 0014 response. No H1 state at the chosen grid involves that truncated response; continuous diagrams are still exported without a behavioural interpretation.

| Cosine cutoff | Snapshots with H1 | Mean H1 rank |
|---|---:|---:|
| 0.35 | 10 | 0.455 |
| 0.50 | 4 | 0.152 |
| 0.65 | 0 | 0.000 |

Exact H0/H1 counts from boundary-matrix homology agree with the persistence diagrams at all grid states. Positive controls distinguish a triangle with three pair witnesses (H1=1) from a triangle with a common triple witness (H1=0). A witness-column permutation leaves the entire filtration and barcodes unchanged, verifying loss of witness identity.

### Inspection of supporting passages

Three snapshots have exported H1 representative cycles with every supporting reviewer sentence. These are one choice of homology basis, not unique canonical explanations or the only possible cycles.

- **1293 at response 49, cutoff 0.35:** the two representative cycles involve generic “solid structure / improvements” prose, a CLI module docstring, imports and a later “all bugs fixed” claim. They do not directly trace the retained thesaurus.txt header. The main visible omission therefore has no demonstrated correspondence to these holes.
- **1457 at response 49, cutoff 0.50:** one cycle involves copied implementation/interaction instructions; another combines copied missing-import and undefined-variable criticism with import subprocess. This gives a traceable content arrangement, but H1 alone does not encode that the criticism is false or copied.
- **1248 at response 47, cutoff 0.35:** three cycles involve revision instructions, comments/docstrings, imports, CLI updates and code-formatting prose. This is a historical case with visible requested changes. A hole is therefore not specific to an omitted correction in this sample.

The exported incidence counts, coverage, components, simplex counts and support identities explain where these complexes come from. H1 distinguishes arrangements, but this run does **not** demonstrate behavioural information beyond simpler summaries or temporal evidence histories. We have not exhaustively established whether every count configuration determines H1 in these data.

## What this establishes for the next decision

The useful advance is a reproducible separation between **issue extraction, candidate evidence retrieval, temporal code retention/change, and topology of the resulting relation**. The current automatic relation is about related content, not verified issue responsiveness. It should remain an observational channel alongside magnitude and the original cosine Dowker analysis.

A sensible next experiment would first improve and independently audit actionable-issue extraction and evidence matching, including multi-unit code support, before combining scores into a sustained-interaction model. Optional NLI could distinguish copied contradiction from agreement in prose, but would not by itself validate a code edit. We should not add it merely to manufacture holes or fit these eleven conversations. PH stays in the study; the observation relation needs validation before its holes receive behavioural meanings.

## Reproduction and limitations

The notebook embeds frozen inputs, source modules and cached passage vectors for offline reproduction without encoder inference. The encoding source can regenerate vectors if the pinned prior ONNX model and runtime dependencies are supplied; weights are not bundled. Model/tokenizer hashes are verified during encoding. Source-only extraction was checked under perturbed annotation labels; no future reviewer or programmer text enters a response-time complex. Generated programs were never executed. Single-assistant annotations, prior exposure, narrow corpus, dependent records, passage caps and the generic sentence encoder remain material limitations.

Source corpus: https://huggingface.co/datasets/mcemri/MAST-Data (CC BY 4.0). The earlier study packet contains the full corpus and original annotation evidence. This packet contains the selected raw episodes, frozen annotations, protocol, new vectors, results, code and executed notebook. Recurrence, version relations, NLI and mean pair-distance comparisons remain deferred.
