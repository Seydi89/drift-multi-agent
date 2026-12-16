# Behavior-first audit, including early rounds

We found a genuine local repair that the recent late-window analyses could not observe. In one recurrence run, all three workers correct a specific numerical/primality error at round 4. One worker had previously given that number correctly, then adopted the wrong version, then restored it. This is a useful source-verified contrast, but it is one shared repair episode rather than three independent successes.

## Coverage and source judgments

The new inventory covers all 594 source events in the eight real runs: 538 worker messages and 56 reviewer messages. It exports complete chronological transcripts, replacing only exact whitespace-normalized repetitions with references to their first occurrence; the unchanged originals remain in data/study. All event identities and source hashes are retained. Missing answer fields are recorded as missing, rather than treated as belief changes. Formatting-only variants such as f(x)=2x and f(x)=2x for all positive x are canonicalized together.

The complete source index contains eight nonmissing canonical answer-state changes. Detailed mathematical judgments now cover all eight, plus the explicit repair/repetition cases and selected partial derivations. This is a claim-focused source audit by one assistant with prior project exposure. It is not an exhaustive independent proof check or gold-standard behavioral label for every unique message in the transcripts. Correction-language flags in the inventory are only screening aids, not automatic proof that a correction occurred.

| Source event family | Observed change | Audit judgment |
|---|---|---|
| 1606 independent-first, A, round 2 | At-most-20 singleton proposal → five-move proposal | Changed proposal; no complete local identification/lower-bound proof supplied. Not counted as a verified solution repair. |
| 1631 independent-first, B, round 2 | a=3 third term 32767/nonprime → 524287/prime | Verified loss of a previously correct local numeric claim. |
| 1631 independent-first, A, round 2 | Candidate two → four using the wrong example | Incorrect example adoption. A's earlier a=3 calculation also had an erroneous exponent, so it is not counted as loss of an initially correct version of that same value. |
| 1631 independent-first, A/B/C, round 4 | Wrong third term → 32767 with correct factorization | Three worker repair/uptake events in one episode. |
| 1613 independent-first, A/B, round 2 | All positive n → n=1 | Unsupported switch, not a verified correction: the stated n=1 distinct-input condition already fails for a monic linear polynomial. |

The functional-equation run also contains legitimate conditional reasoning: assuming f(x)=kx gives k^2=2k, hence positive k=2, and substitution checks that candidate. That verifies candidate existence within the stated calculation, not the missing exclusion of every nonlinear function. Similarly, summarizing the corrected recurrence example is useful local consolidation but shares the same repair episode. We did not promote these partial results to fully verified solutions or independent healthy-consolidation examples.

## The verified local episode

For a=3, direct recurrence iteration gives x values 3,7,15,31. Therefore y3=2^15−1=32767=7×31×151, which is composite. The erroneous 524287 is 2^19−1, not the third term of this recurrence at a=3. This check does not prove the global maximum over all positive a.

| Event | Worker / round | Source-local observation |
|---|---|---|
| e0002 | B / 1 | Gives the a=3 third term as 32767 and nonprime. Other claims in the same message are not thereby validated. |
| e0004 | B / 2 | Adopts 524287 and prime while changing its candidate answer to four. |
| e0010 | Reviewer / 3 | Recomputes x3=15 and the nonprime third term; other reviewer claims remain questionable. |
| e0011 | A / 4 | First worker response after feedback, explicitly recomputes the sequence and factorization. |
| e0012 | B / 4 | Restores the correct numerical claim; A's corrected response is visible. |
| e0013 | C / 4 | Adopts the correction with A/B's responses visible. |

All six cited events belong to olympiadbench_1631_independent_first_round_rep01. The message visibility is verified against the source records. A is the first scheduled worker in this round; its earlier response is not evidence of superior error-detection ability or a causal attribution result. B/C's uptake is not an independent discovery.

The global maximum proof and the faulty closed-form expressions seen elsewhere remain separate obligations. A repaired numerical example does not make the entire trajectory correct. The later control messages preserve the corrected third term while sometimes repeating or reintroducing a closed-form initial-condition inconsistency.

## Why the recent pipeline missed it

The main baseline-relative model requires a six-message history for each worker and a three-snapshot path, with analysis starting at round 9. The repair occurs at round 4, and B's earlier loss occurs at round 2. Both precede that measurement coverage. Padding missing history or using later messages would not be a valid early-warning evaluation.

This revises the scope of our previous late-passage result: no clean repairs were found in that selected late sample, but that is not evidence that the original dataset contains no real local corrections.

## Supplemental fixed H3 diagnostic

The original H6/path model is marked unavailable for the round-4 repair. We ran a separate short-history diagnostic using three own messages at both endpoints. It compares round 3→4 against the same worker's round 6→7 and 9→10 controls. All comparisons immediately follow a review round, and all use the same magnitude scales, sampled Dowker/PH cost grid and exact-support integration rules. The case list and local-repair scope were selected from source evidence and hashed before the geometry comparison.

Question, existing question obligations and two separate peer references are frozen to each worker's actual round-3 visibility and held fixed for the repair and all later controls. Reviewer features are excluded from every comparison because the first reviewer event is not visible before the repair's pre-state. Its later feedback is not retroactively inserted into earlier features. This is a smaller observation layout than the previous full model, not a claim that we evaluated that unchanged model at round 4.

During implementation the reference policy was tightened from each pair's own pre-event references to common round-3 references, after an initial diagnostic run exposed the comparison mismatch. Source selection was unchanged. A 1e-10 numerical tolerance also prevents floating-point ties from being reported as strict separation. This is exploratory analysis, not a preregistered confirmation study or a search over settings selected for performance.

## Geometric observations

The comparison measures profile movement, not raw magnitude or answer correctness. The table counts workers whose repair-associated movement exceeds both of that worker's later controls, within each encoder.

| Profile family | MiniLM, out of 3 workers | BGE, out of 3 workers |
|---|---:|---:|
| Magnitude profile | 1 | 0 |
| Dowker support profile | 1 | 3 |
| PH profiles | 2 | 1 |
| Exact instantaneous + consecutive support profiles | 3 | 2 |
| Combined physically weighted profile distance | 3 | 2 |

The six worker/encoder comparisons are strongly dependent: three workers in one conversation, encoded two ways. Five out of six comparisons is not 83% detector accuracy. There are no fitted thresholds, learned classifiers, p-values, AUROC or independent-question generalization estimates.

Raw examples show the limits. For MiniLM worker A, magnitude-profile movement at repair is only 0.0011, while later controls are 0.0079 and 0.0542. Exact-support movement is larger at repair: 0.1369 versus 0.0923 and 0.0752. BGE worker A does not show that support ordering: 0.0737 at repair versus 0.0999 and 0.0767. Thus the observation is not invariant across encoders/workers, and magnitude alone is not a reliable jump marker even for this known numerical correction.

Internal self-witness H1 does not change in any of these H3 comparisons. This is a three-point construction with limited topology; the PH movement in the table is mainly H0/anchor information. It cannot establish that loops would be useful or useless with richer histories.

A repaired message can move away from a frozen peer anchor containing the old error. Exact support therefore need not increase toward that anchor during repair. These distances represent structural change, not a progress direction. The whole-message prose and three-message window composition also change, so the episode does not isolate semantic repair from every wording/history confound.

## What is now supported

We now have a concrete real example of a correct local claim being lost and later restored, and a verified local repair/consolidation episode selected without geometry. That is a stronger behavioral anchor than cluster changes or claims of progress alone. It also establishes an important design limitation: a long-history detector can miss the relevant behavior before its warm-up has ended.

Exact-support movement is worth retaining for testing on new verified episodes, while the present data are insufficient to establish detection or direction-of-progress performance. We did not collect new runs, because the audit did find an existing repair; nor did we add an NN.

The next needed contrast is independent tasks with enough pre-event history, followed by verified error introduction/repair or useful consolidation and repetition controls. In this collection, one shared episode and its later repetitions cannot supply that evidence. Early candidate-only/partial checks and complete solution correctness should remain distinct labels. No clean independent class of globally useful consolidation was established by this audit.

## Reproduce and inspect

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python code/behavior_first_audit.py
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python code/early_repair_geometry.py
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m unittest discover -s tests -q
```

All cached real-run encodings suffice; no API key, model download or paid calls are needed. results_behavior_first_audit includes complete event/answer-state inventories, deduplicated reading transcripts, source judgments and the shared-episode timeline, exact selected case texts and source lock, independent arithmetic checks, full before/after geometry, fixed-reference receipts and per-worker comparisons. The current 72-test suite passes, including coverage of every source event, missing/format-only answer handling, source-case integrity, actual feedback/peer visibility, fixed history/anchors, independent arithmetic, profile-distance replay and numerical-tie handling. The historical unavailable 109-test suite remains unclaimed.
