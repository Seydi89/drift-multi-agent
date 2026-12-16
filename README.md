# Testing Drift Signals and Auditing Repairs in Multi-Agent LLM Workflows

## Contents

- [The question](#the-question)
- [How the pilot evolved](#how-the-pilot-evolved)
- [Findings](#findings)
- [Lessons learned](#lessons-learned)
- [Limitations](#limitations)
- [Run the analyses](#run-the-analyses)

## The question

If you give a few LLM workers the same task, with one reviewer responsible for the feedback, is it possible to see when one of them keeps drifting away from a requirement using topological data analysis (TDA)? That was the starting question. I tried answering this by comparing how the messages moved over time, using magnitude profiles, Dowker complexes and zigzag persistent homology. Within the [limits of this project](#limitations), that wasn't enough on its own, so I also traced individual review comments through the reasoning or code to see what actually changed.

**Drift** means a departure from a task requirement that persists across turns. **A repair** is a change that resolves a specific issue, verified against the reasoning or code. A reply can leave an issue open for one turn. Establishing drift requires following the issue across later replies.

**Main result.** The topological measures I used couldn't successfully tell drift apart from other changes. The topology also shifted due to other reasons in similar ways, like when a reply was only reworded or when the reviewer's feedback changed. Tracing review comments let me confirm specific repairs. In the coding runs, the tasks turned out to be too easy for this setup, so there were no persistent failures to track.

## How the pilot evolved

### 1. Start with patterns that might flag drift

| Potential drift signal | How the pilot looked for it |
| --- | --- |
| A worker keeps returning to the same answer after feedback, or its replies become less similar to the review and its peers. | Track answer repetition and compare semantic distances to the reviewer and other workers. |
| One worker keeps circling the same approach while the others explore alternatives. | Compare **magnitude profiles**, which measure how varied each worker’s recent messages are at different scales. |
| One worker’s replies lose connections to a task requirement that its peers keep addressing. | Use **Dowker complexes** to link responses through shared parts of the task or reviewer feedback. |
| A split between workers persists across several rounds. | Use **zigzag persistent homology** to track how long groups and connections last as messages enter and leave the analysis window. |

The combined question was whether a worker’s responses kept following a different path, and whether that difference could be traced to a particular requirement.

### 2. Compare workers and check the obvious confounds

Three GPT-4o mini workers and a GPT-4o reviewer ran four OlympiadBench problems twice. In one setup the workers answered independently in the opening round. In the other they saw earlier answers as they were posted. Both setups used shared conversation history after that round.

Separate controls used real conversation openings from two MAST-Data tasks, Checkers and Sudoku, with authored continuations. One Checkers branch kept treating ordinary movement tests as sufficient after the reviewer asked for a check that captured pieces were removed. Other branches preserved the requirement, departed briefly, or recovered later. Paraphrases tested how much wording alone could move the measures. [Controlled examples and protocol](topology/behavior-pilot/PROTOCOL.md)

### 3. Follow the issue after feedback

Some of the patterns in the table appeared in useful revisions and in replies that left the issue unresolved. The next step was to check the reviewer’s criticism against the source and then check the next reply for a repair. That gave the drift analysis a concrete event to follow across later turns.

## Findings

### One verified repair on OlympiadBench

The audit checked the first worker reply after 52 of 56 reviews and verified one local repair. A count of valid, actionable reviewer criticisms whose repair could be assessed from those replies is unavailable. [Review windows](olympiad/analysis/results_v2/review_windows.csv)

1. **The task.** Find the longest initial run of prime numbers in a sequence defined by a recurrence. For `a = 3`, worker B initially gave the correct third term, then switched to the Mersenne prime `524,287 = 2¹⁹ − 1`. The wrong value made the prime run appear to continue.
2. **The criticism and reply.** The reviewer flagged the wrong third term. Worker A was first to reply and recomputed the exponents as `3 → 7 → 15`. The audit verified `x₃ = 15` and `y₃ = 2¹⁵ − 1 = 32,767 = 7 × 31 × 151`. Since the third term is composite, this example ends its prime run before that term. The overall proof remained incomplete.
3. **What happened next.** Worker B restored the correct value after seeing A’s reply. Worker C then adopted the correction with both replies visible. The first-reply audit counted A’s reply. The analysis of the episode tracked all three workers. [Repair episode and source checks](olympiad/analysis/BEHAVIOR_FIRST_AUDIT_RESULTS.md#the-verified-local-episode)

### Drift signals

- **Different behaviours could produce identical topology.** In one controlled construction, a branch that kept following the requirement and a sustained-departure branch had identical barcodes. Harmless paraphrases could also move the diagrams. [Topology controls notebook](topology/mast_drift_controls.ipynb)
- **The worker-run signals needed context.** A worker could repeat a correct result or carry the same error into another round. Semantic distance gave little insight into correctness when the candidate answer was often a number or short expression, even when the response included reasoning. Short zigzag features could arise where adjacent analysis windows were joined. Changing the reviewer’s feedback could move the diagram while the workers’ messages stayed fixed. [Earlier trajectory findings](olympiad/earlier-single-problem-study/FINDINGS.md)

### ChatDev feedback audit

A count of changed code units reached **0.75 in-sample AUROC** across 26 issue–response records from eight conversations, six of which showed a visible requested change. The empirical 95% conversation-cluster bootstrap range was **0.53–1.00**. In one case the relevant function changed while the requested buffering remained absent. Checking the code against the request revealed the unresolved issue. [ChatDev findings](chatdev/automatic-relation/chatdev_automatic_relation_findings.md) · [Bootstrap results](chatdev/issue-action/chatdev_issue_action/results/prior_common_cohort_cluster_intervals.csv)

### Live coding calibrations

The merge-intervals run and the two-task calibration collected **60 replies across 24 worker trajectories**. Every first live reply passed all its task’s executable tests, including in the neutral feedback conditions, and each later reply stayed at full pass. The runs showed that the checks could verify immediate repairs. With no persistent failures in either calibration, the topology comparison remains open. [Live results and conditions](olympiad/analysis/debugging_pilot/RESULTS.md)

## Lessons learned

- **Follow the requirement across turns.** A reviewer can flag something that was already present, and a worker can describe a fix that the reply never shows. Checking the requirement against the source gives each case an outcome that can be audited.
- **Hold the reference fixed when comparing worker responses.** If the review changes at the same time as the response, either change can move the measure. Comparing against the same reference helps show how much movement came from the worker.
- **Count independent cases at the task or conversation level.** Three workers repairing the same issue are three responses to one event. A larger study would need repeated runs with verified repairs, unresolved issues, and harmless revisions.

## Limitations

- **Small trial.** OlympiadBench had one run per problem and opening policy under a small API budget. Four of eight runs hit their token limit, and the single verified repair episode left no basis for a held-out repair test. [Run summary](olympiad/analysis/data/study/study_summary.json)
- **Small encoders.** The analysis used relatively compact MiniLM and BGE-base text encoders. The choice affected the repair comparison. Larger encoders and tasks with longer, prose-heavy responses remain open tests.
- **Limited outcome evidence.** The MAST continuations were authored from two source conversations. The ChatDev records shared conversations, and one LLM annotator with prior exposure to the traces supplied the labels. The code checks covered what was visible in the transcripts.

## Run the analyses

The offline analyses use the included study records, annotations, and cached embeddings. Set up a Python 3.11 or later environment from the repository root. Start each analysis block from the root in a clean terminal or a working copy so you can compare regenerated outputs with the saved results.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### OlympiadBench drift and repair audit

```bash
cd olympiad/analysis
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python code/behavior_first_audit.py
python code/early_repair_geometry.py
python code/review_windows.py
python -m unittest discover -s tests -q
```

The audit exports the event inventory, repair comparison, and first-reply audit table. It uses the bundled MiniLM and BGE caches. To check the original collector with fixtures, run `python study.py run --dry-run --limit 1` from `olympiad/collector/`.

### Controlled Dowker and zigzag pilot

```bash
cd topology/dowker-zigzag-pilot
python analysis.py --output results_my_run
```

Choose a fresh output directory for each run. The bundled notebook shows how the complexes were built and how the branches were compared. [Executed notebook](topology/dowker-zigzag-pilot/dowker_zigzag_pilot.ipynb)

### ChatDev feedback audit

```bash
(cd chatdev/automatic-relation &&
 python chatdev_automatic_relation/automatic_relation.py &&
 python chatdev_automatic_relation/inspect_structure.py)
(cd chatdev/issue-action &&
 python chatdev_issue_action/issue_action.py &&
 python chatdev_issue_action/temporal_and_topology.py &&
 python chatdev_issue_action/verification.py)
```

The scripts use the bundled passage vectors. The results contain issue-by-issue comparisons, the AUROC table, and the conversation-level bootstrap. [Score table](chatdev/automatic-relation/chatdev_automatic_relation/results/common_cohort_scores.csv) · [Issue-action extension](chatdev/issue-action/chatdev_issue_action_findings.md)

### Coding calibration replay

```bash
cd olympiad/analysis/debugging_pilot
python pilot.py replay
OPENBLAS_NUM_THREADS=1 python analyze_pilot.py --encoder lexical
OPENBLAS_NUM_THREADS=1 python -m unittest discover -s . -p 'test_*.py' -q
```

The replay uses authored examples to check the pipeline. For an optional live run from this same directory, set `DRIFT_OPENAI_API_KEY` in the task’s private environment and run `bash run_merge_intervals.sh` (36 calls) or `bash run_calibration.sh` (24 calls). The launchers save replies and usage records in their respective results directories.

## Data sources

The math problems and reference solutions come from OlympiadBench. The ChatDev traces and the opening conversations for the topology controls come from MAST-Data. The controlled continuations were authored for the pilot. [OlympiadBench source and license](olympiad/collector/SOURCE_NOTICE.md) · [MAST-Data](https://huggingface.co/datasets/mcemri/MAST-Data) · [Topology data attribution](topology/dowker-zigzag-pilot/DATA_ATTRIBUTION.md)
