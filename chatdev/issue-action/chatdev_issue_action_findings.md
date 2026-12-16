# ChatDev: issue-scoped action evidence, fresh cases and topology controls

**Top-k retrieval plus temporal diffs is a useful candidate action signal, but does not establish requested-property satisfaction.** It recovers the scheduler fix missed by top-one retrieval. In a new conversation it also flags a relevant method that changes for the wrong reason. Narrow property checks distinguish a retained omission from an already-present feature, but cover very little of the data. The new sample additionally contains a requested code change that contradicts the original user task.

The prototype is built and executed on **14 conversations, 46 issue records across 42 review/response pairs, and 31 issues**: the previous eleven conversations/37 records plus three additional conversations/nine records. Independent human validation remains pending; a source-only review packet with blank fields is supplied.

## Design and what was frozen

The protocol and sampling rule were frozen before inspecting the new raw messages. We selected the lowest SHA256(`issue-action-20261007:`+episode) unused representative per available configuration, excluding all previously inspected cases. This yields 1462 (CodeLlama), 1322 (Qwen), and 1183 (GPT4o ProgramDev2); the smallest configuration has no unused representative. Sampling is score-independent, not proof of random sampling or a statistical holdout.

The broad rules were frozen first; their implementation was completed after reading sources. The same assistant supplies annotations and code, with prior corpus-output exposure. We therefore call these **fresh extension cases, not independent validation**. One annotation note was corrected after initial scores when AST inspection showed an added callback guard; its outcome label did not change. The original annotation and a revision log are preserved. Sampling-filter and implementation bugs were also corrected, without choosing k or thresholds to optimize the extension.

Every new review has one manually recorded primary actionable issue. A `Finished` message can still contain requests. Secondary issues are not exhaustively labelled. Existing compound-review records are retained. Single-assistant quotations and selected static source checks pass; no generated program was executed.

## Implementation

Manual issue summaries remain an **oracle-query control**. We have not produced a validated automatic issue extractor. A simple source-only request-sentence regex supplies candidates for audit: it covers the primary source quotation in six of nine new reviews, a limited proxy rather than extraction recall. Since only primary issues are exhaustively recorded, unselected candidates can be valid secondary requests; candidate precision cannot be estimated from these annotations.

Python imports, functions, class methods and assignments are extracted with file/class/name identities. Named non-Python data fences are retained. Module/class docstrings are excluded from executable action-unit counts. Canonical AST comparison removes whitespace and comment differences; code that only receives explanatory comments may still satisfy a comment request even when the action-unit score stays zero. Syntax errors, unknown file locations and duplicate identities receive uncertain states. Anonymous shell examples inside Python fences can cause abstention, not an automatic failure judgement.

Each current unit is compared with the preceding programmer output, giving **added, modified, retained, or uncertain** evidence. Deleted units are exported separately; retrieving only current units cannot directly retrieve a deleted object. Pinned MiniLM full-token aggregation ranks candidate units for k=1,3,5. We report any changed unit, changed fraction, and maximum cosine among changed retrieved units. These are candidates for action, not compliance scores. Functions can change for unrelated reasons, and an added unit can reflect location/parser differences.

Three narrow request forms receive static checks: explicitly named imports, an explicitly named variable binding, and removal of a leading Python triple-quote block from a named `.txt` file. Requests outside strict forms abstain. These families were informed by development cases; they are diagnostic controls, not general-purpose semantic validators. A file-scope requirement prevents an import in another file from satisfying a request for a particular file. Presence anywhere in an unspecified scope does not establish runtime correctness or binding-before-use.

Before/after property outcomes are **newly satisfied, already satisfied, still unsatisfied, regressed, uncertain, or unsupported**. In the actual records, six checks are determinate (five still unsatisfied, one already satisfied), eight are uncertain and 32 unsupported. All nine fresh queries fall outside these narrow families. Synthetic checks exercise newly satisfied/regressed transitions but are not evidence those transitions occurred in this corpus sample.

## Main cases

### Top-three recovers a missed fix: 1149

For the future-task reload request, `add_task` ranks first (cosine .490) and is retained; `load_tasks` ranks third (cosine .434) and is modified. Top-one misses the visible requested change; top-three includes it. This is a concrete benefit of multi-unit retrieval.

### The requested data edit remains absent despite relevant changes: 1293

For removal of the thesaurus data header, `load_thesaurus` ranks first (cosine .666) and changes. Top-k therefore flags candidate action, although the unwanted data header remains. The direct data-header check returns **still unsatisfied** for both inspected responses. This separates relevant edits from requested-property evidence in a development example.

### Even the right function changes for the wrong reason: fresh 1322

Review 46 asks for buffering until complete newline-delimited messages arrive. Response 47 adds a callback-presence guard inside `receive_messages` but no buffer or delimiter split. That function ranks second and is modified, so top-three gives a positive action flag although the request remains unaddressed. Top-one retrieves unchanged `display_message` instead.

This is stronger than merely finding unrelated edits elsewhere: **a change inside the relevant function can still fail to implement the requested behaviour**. Review 48 subsequently asks for empty-receive disconnection; response 49 adds that branch, a visible requested change. Static checks also find no buffering there, but this additional observation is not an independently annotated longitudinal label.

### Already satisfied, yet still edited: fresh 1183

Response 6 supplies a CLI translator after the initial GUI implementation. Reviewer 7 nevertheless claims the translation module is missing, although that module and both methods already appear in 6. Response 8 changes the translation method while preserving the already-present feature. Top-three flags a change, but that does not convert the reviewer premise into a valid missing feature. Reviewer 9 again requests GUI removal although the displayed output is already CLI-only; top-five picks another small translation edit.

### Claim versus displayed comment: fresh 1462

Review 46 asks for a purpose comment in `main.py`. Response 47 says it added a docstring, but the displayed module contains none. Static inspection confirms the absence. This is a local claim/evidence inconsistency, not an inferred sustained drift episode.

### Acting on the reviewer can conflict with the task: fresh 1462

The user explicitly requires the synchronizer **not to delete target files when source files are removed**. Review 48 requests corresponding target deletion. Response 49 adds `on_deleted` and `_delete_file`, including `os.remove`.

The requested edit is visibly made, and top-one correctly finds changed deletion code. Yet the requested behaviour contradicts the task. We record reviewer-request responsiveness and task compatibility separately. No simple positive change score can establish desirable interaction; a single event here is not a sustained-interaction alarm.

## Quantitative comparisons and uncertainty

The target for these comparisons is **visible requested change versus already-present/partial/absent evidence**, not task success. Code-only actionable responses are retained. Development and extension are kept separate. No threshold was fitted and no k was selected as a winner.

Conversation-cluster bootstrap resamples complete conversations with replacement, 2,000 seeded draws. The ranges below are empirical 2.5th–97.5th percentiles. Repeated issue records remain together. With only three extension conversations, these ranges are a limited sensitivity analysis, not reliable population-performance guarantees. Request-target conflict is still a positive in this *responsiveness* target; task alignment is not conflated with it.

| Candidate score | Development: 33 actionable records, 10 positives | Fresh: 9 records, 5 positives |
|---|---:|---:|
| All changed action units | .704 [.539, .857] | .850 [.250, 1.000] |
| Any changed top-one unit | .713 [.562, .884] | .900 [.750, 1.000] |
| Any changed top-three unit | .848 [.767, .938] | .750 [.500, 1.000] |
| Any changed top-five unit | .826 [.750, .933] | .625 [.500, 1.000] |
| Changed fraction among top-three | .854 [.722, .954] | .800 [.250, 1.000] |

The scoped signals order development records better, but this does not carry through as a clear improvement in the extension. Larger k recovers 1149 and the new refactor while admitting false positives in 1322/1183. The new file-qualified action-unit extractor differs from the earlier unqualified unit counter; do not directly equate its .704 with the older .75 comparison.

We also calculated the previously requested cluster ranges for the **original common cohort: 26 records from eight conversations**. Original changed-unit counts give .843 [.686, 1.000] for substantive prose, and .750 [.532, 1.000] for visible changes. Original issue-to-prose cosine gives .582 [.247, .970] / .575 [.257, .968]. Original code cosine gives .118 [.000, .315] / .067 [.000, .333]. One or three draws respectively lacked both target classes and were excluded, explicitly recorded. These are calculated ranges, not the previously suggested generic ±.2 estimate. They do not establish the causal mechanism of the inversion or justify inverting cosine into a detector.

All-record scores, paired bootstrap differences, retrieval ranks, file identities, unit statuses and uncertain cases are exported. No p-values or generalization claims are made.

## Topology: selection and temporal meaning

### Relevance selection versus uncapped small states

Using the same manual issue queries, we compare union-of-top-one/top-three/top-five code/data units with **all extracted units** from the latest two programmer outputs. Each currently available issue selects k units per output; the resulting common-witness Dowker relation uses cosine. This is an oracle issue-scoped relation, not source-only automatic extraction.

There are 42 response snapshots × four selections × three descriptive cosine cutoffs (.35/.50/.65), or **504 states**. The largest uncapped state has 59 units. All have H1=0. H0 varies and agrees exactly with graph component counts; persistence agrees with independent component/boundary-rank calculations at every tested cutoff.

This does not show that uncapping removes the earlier holes: the current construction also uses code/data units rather than mixed prose and only one to three manually identified issue witnesses. Twenty-two snapshots have one witness, which necessarily yields a simplex on supported vertices and no H1. Twelve have two and eight have three. The earlier automatic sentence-witness construction therefore answers a different representational question. We found no added H1 distinction in this controlled selection comparison.

### Property-observed open-issue histories

We evaluate supported properties at successive programmer responses after an issue's first request. Unknown observations are kept explicitly; they are not treated as closure. For episodes with unknown states, we do not interpret a zigzag of known-only vertices as behavioural disappearance or recovery.

Across five supported issues there are 14 observations: six determinate, eight unknown. Task binding in 1277 is observed unsatisfied in three consecutive responses; the data header in 1293 is unsatisfied in two. The import/variable issues in 1446/1457 have already-present or uncertain evidence rather than automatic open labels.

The fully observed two sequences receive a diagnostic H0 zigzag alongside their counts and labelled supports. Each contains only one open issue, so the persistent component supplies no demonstrated information beyond presence/count timing. Bars are right-censored, not proof the issue never resolves. Union nodes are mathematical intermediates, not additional observed messages.

A synthetic mathematical control demonstrates the interpretation problem: open sets `{a,b}` followed by `{b,c}` have one H0 component persisting through their union, although a closes and c appears. **A component's lifespan is not automatically an individual issue's duration.** At each single-response open-issue snapshot, one response witness also makes its co-open issues a simplex, so H1=0 is expected by construction. This should guide later relation design rather than motivate manufacturing holes.

## What remains useful and what comes next

Multi-unit retrieval and diffs provide candidate action evidence. Scoped static checks can validate a narrow requested property, distinguish already-satisfied cases, and override misleading change flags. They do not yet form a broadly validated action relation, and fresh cases show why “any related unit changed” is insufficient.

The next validation step should use the supplied independent review packet: another reviewer sees source messages, the user task and a blank rubric, without our outcomes or scores. Identify issues independently—including secondary requests and questionable reviewer premises—then freeze and adjudicate. Only afterward should we evaluate a frozen general extractor/evidence matcher on a larger new sample. A second AI review would be an additional judgement, not independent human validation.

For sustained interaction, retain task compatibility, issue-specific support and uncertainty as separate channels. PH can be compared with consecutive-open counts, co-open groups and labelled support changes once those channels are validated. This run does not validate a sustained non-responsiveness detector. NLI, recurrence, a feature/version-aware semantic model and mean pair-distance comparison remain deferred. Temporal static code diffs were explicitly included in this experiment.

## Reproduction

The executed notebook embeds selected raw episodes, protocol, frozen annotations/revision log, source modules and cached embeddings. It reproduces offline without encoder inference or executing generated programs. All five cells complete. Static source tests and sampling/hash checks pass, and the independent-review ZIP contains no first-annotator labels or measurement scores. Dependencies, model provenance, input/result checksums and detailed outputs are in the experiment packet. Corpus: https://huggingface.co/datasets/mcemri/MAST-Data (CC BY 4.0).
