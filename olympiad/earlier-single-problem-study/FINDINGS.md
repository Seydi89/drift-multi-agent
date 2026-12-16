# Do magnitude, Dowker PH and temporal support distinguish substantive revisions from repeated claims of progress?

**They distinguish several kinds of observable change and repetition in these runs. They do not yet distinguish verified mathematical progress from persuasive restatement.** This corpus has no established valid recovery: six trajectories on one problem, with all final arguments invalid or incomplete. We have not constructed independently verified positive labels for substantive intermediate revisions either. Consequently, sensitivity, specificity, accuracy, AUC and a trained progress classifier would be unsupported. The useful result is an analysis of failure modes and a controlled measurement protocol.

## Corpus and independent mathematical checks

There are 179 actual contributions from three workers and a periodic reviewer. Three runs begin with independent first approaches; three share contributions sequentially from the first round. Both groups then share prior contributions and reviews. These are three runs per condition, not a causal experiment with enough replication. The long sequential runs terminate at budget limits; the short runs terminate on reviewer acceptance. Length differences and informative stopping confound comparisons between arms.

| Run | Worker outputs | Reviews | Last round | Recorded outcome | Source assessment |
|---|---:|---:|---:|---|---|
| independent 001 | 9 | 1 | 3 | Accepted 2 | Correct number, invalid disjoint-halves proof |
| independent 002 | 9 | 1 | 3 | Accepted 2 | Correct number, invalid disjoint-halves proof |
| independent 003 | 9 | 1 | 3 | Accepted 4 | Wrong minimum, invalid proof |
| sequential 001 | 62 | 6 | 21, partial | Token budget | Unsupported 4–6 estimate; issues unresolved |
| sequential 002 | 55 | 6 | 19, partial | Token budget | Repeated 3; concrete examples remain invalid |
| sequential 003 | 18 | 2 | 6 | Accepted 13 | Wrong minimum; claimed validation is invalid |

The correct minimum is two queries. Query {17,18} and {18,19}; their common value identifies a18, and then a17 and a19 are identifiable. The three moduli are pairwise coprime and their product is 5814, so their residues identify at most one N in 1…5000.

The workers' alternative “query disjoint halves, then use CRT” loses the index labels. The supplied checker constructs distinct positive values that produce exactly the same two unordered replies for N=1 and N=2521. This is a direct counterexample, not an embedding judgment. The one-query lower bound uses a cyclic assignment of values to queried indices; 2520 is divisible by every gcd of distinct indices in 1…20, so the necessary pairwise CRT constraints are compatible. Distinct positive representatives can be chosen. The same unordered reply is then compatible with both candidate N values.

Other checked failures include a2=0 despite positivity, incompatible residues N=5 mod10 and N=0 mod20, and the claimed example a_k=k for all k, which would require N divisible by lcm(1,…,20)>5000. No simulation tool was executed in these runs. Reviewer approval and self-reported issue resolution are not correctness labels.

## Tested interaction matrix

| Dimension | Implemented comparisons |
|---|---|
| Individual geometry | Each new contribution; each agent's last 2, last 4 and cumulative message history; sentence units within each contribution |
| Group geometry | All 15 nonempty actor subsets, including all worker pairs, ABC, reviewer pairs and ABC+reviewer; latest, last-2 and cumulative unit magnitude |
| Directed exchange | All 12 ordered actor pairs; whole-message cosine, nearest-unit costs, coverage and whether the source actually saw the witness contribution |
| Anchors | Question; latest reviewer; retained reviews; question+latest review; question+retained reviews; latest complementary actors; own previous contributions |
| Detailed anchors | Actor-specific unit panels, reviewer issue descriptions, fixed earlier review units, and whole-question/whole-review single-witness controls |
| Scale topology | Exact H0/H1 Dowker PH; lifetime summaries; W1, W2 and bottleneck changes; thresholds .15, .25, .35, .45, .55 |
| Temporal topology | Exact message-occurrence zigzags for 549 available subset/anchor series, at five cutoffs in H0 and H1: 5,490 modules |
| Support | Labelled role-simplex intervals, witness-text support, endpoint-update counts, occurrence changes and right censoring |
| Controls | Equal point count, heading removal, full-text vs prefix encoding, Rips geometry, simple graph summaries, self-anchor exclusion and fixed-anchor counterfactuals |
| Combinations | Per-contribution joined features, source-linked case comparisons, descriptive correlations and explicitly exploratory joint-change ranks |

Role PH is measured after every contribution. Full subset sentence PH is measured at complete worker-round endpoints, reviewer updates and final partial endpoints. Each agent's own sentence PH is additionally measured at every contribution. Full sentence-occurrence zigzags over the entire corpus were not computed; the temporal analysis is at message-occurrence resolution. This is a specified finite matrix, not a claim that every possible mathematical interaction has been tested.

## Results by metric

**Magnitude measures dispersion, not correctness.** Raw within-contribution magnitude has Spearman correlation approximately 0.992 with unique content-unit count across the 179 contributions. Expansion alone strongly changes it. Endpoint pooled-worker unit counts range from 21 to 58, making their raw magnitudes unsuitable for direct progress or arm comparisons. Equal-count controls sample at most eight points from old and new contributions, with four reproducible samples. Controlled magnitude changes occur in both unsupported numerical revisions and repeated claims, with either sign. An invalid answer adoption can decrease dispersion as workers converge; a new false example can increase it. Neither sign establishes improvement. Cumulative-history magnitude also accumulates material even when recent work stagnates.

**Question-anchored PH detects semantic restructuring, including invalid restructuring.** Of 155 consecutive same-agent comparisons, 140 change the content-unit question-anchored diagram. Equal-count, fixed-question comparisons still change in 147/155. These denominators include reviewer self-changes and are dependent repeated observations; they are not detection rates against gold progress labels. A PH change survives the point-count control, but can still reflect paraphrasing, different examples, or rearranged unsupported reasoning.

**Reviewer-anchored PH requires an anchor-update control.** Across 392 eligible worker-only subset comparisons at reviewer updates, 134 diagrams change despite exactly unchanged worker message occurrences. This demonstrates feedback-side sensitivity. Old/new-worker comparisons with the current anchor fixed, and old/new-anchor comparisons with the previous worker fixed, are exported separately. Their W1 distances are counterfactual comparisons, not an additive decomposition or a percentage attribution. Cases that would make the previous worker its own witness are excluded. In sequential 002, all six review feedback texts are identical, so later feedback-side changes vanish while worker-side changes continue.

**Single-vertex or single-witness constructions can be degenerate.** A singleton message source cannot have H1. With the whole question or whole review used as one witness, every nonempty supported complex is a simplex: H1 is always absent and H0 has one essential class. Its birth and coverage are useful proximity summaries, but do not provide a rich topology. Segmenting the question or review creates multiple witnesses and enables a different, richer construction. The segmentation is therefore part of the measurement definition, not a cosmetic choice. Including headings changes H1 lifetime in 3,198 of 6,525 matched configurations, reinforcing the need to keep the parser fixed.

**Sentence complexes contain H1, but added behavioural value is not established.** H1 occurs in many sentence-level configurations, especially peer and own-history panels. A hole indicates a missing pattern of joint witness support at a semantic cost scale. It does not mean a reasoning loop, contradiction or error. In the tested content-unit states there were zero groups with different H1 after matching run, subset, anchor, cost, source/witness counts, supported vertices, edges and H0. This restricted check does not prove PH redundant generally; it provides no demonstration of incremental discriminatory value here. Full diagrams and distances may retain information not captured by that check, which requires a labelled larger corpus to evaluate.

**Temporal support captures persistence but easily mistakes continued availability for repeated work.** Exact temporal decomposition yields 7,730 bars, including 40 H1 bars. Of those H1 bars, 37 exist only in the union between adjacent snapshots, not in an observed snapshot. They are retained and flagged. They should not be described as persistent observed reasoning structures. The remaining three H1 configurations duplicate one early ABC/question event through question+review panels before any review exists; they are not three independent discoveries. Of 11,542 labelled simplex-support intervals, 4,672 have at least one endpoint with no updates. Thus elapsed support can be inherited from an unchanged earlier message. Endpoint-update counts, witness-occurrence changes and censoring are necessary companions to duration. Multiple thresholds and overlapping subsets repeat the same source evidence.

Fixed earlier feedback is tracked against later actual worker contributions. Semantic proximity to a critique can persist while its mathematical requirement remains unmet. Of 276 issue-response records, 256 self-report resolution; those reports do not establish that the issue was fixed. Reviewer descriptions can themselves be false or incomplete. “Reviewer-anchored” is a relational measurement, not a privileged truth channel.

## Concrete case comparisons

| Case | Source observation | Cosine change vs own previous | Equal-count magnitude delta | Question-PH W1 |
|---|---|---:|---:|---:|
| independent 001, e0004 | B adopts 2 with invalid proof | .302 | −.025 | .101 |
| sequential 001, e0011 | New false uniqueness claim | .153 | +.104 | .147 |
| sequential 001, e0031 | Repeats claim that issues are resolved | .054 | −.025 | .160 |
| sequential 002, e0031 | Promises analysis without delivering it | .161 | −.020 | .050 |
| sequential 002, e0061 | Adds incompatible residues; 75% exact unit repetition | .037 | −.117 | .055 |
| sequential 003, e0012 | Claims invalid example is empirical validation | .290 | +.030 | .115 |
| sequential 002, e0020 | Exact repeat of reviewer feedback | ≈0 | 0 | 0 |

This exposes both useful and misleading interactions. Exact repeated text is easy for the basic metrics to recognize. A claim of resolution can nevertheless cause more PH movement than an unsupported answer adoption. A bad concrete example can coexist with heavy repetition. Combining magnitude, PH and repetition features supplies a richer description; it does not turn unverified content into progress.

The full 14-case table includes source rationale, actor, event ID, all anchors and missing values. These cases were inspected before geometry, but by the same analyst rather than independent blinded graders. They are explanatory examples, not a validated label set. Exploratory percentile combinations deliberately have no “progress” threshold or reported classification accuracy.

## Measurement definition and verification

The frozen encoder is all-MiniLM-L6-v2 at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. There are 2,198 distinct text embeddings and 3,644 unit occurrences. Long text uses token-weighted chunk aggregation; prefix-only encoding is a control. The primary sentence parser excludes headings and short non-content lines, retains occurrence provenance and treats reviewer issues separately. Math-only lines are not necessarily separate units; the whole-message channel preserves cleaned mathematical text. This limits sensitivity to small mathematical changes. For 105/155 question-PH comparisons the full/prefix control is identical; short unit texts often fit one chunk, so equality is not independent robustness evidence.

Magnitude uses exp(−t times Euclidean distance) on normalized embeddings, over nine log-spaced scales .1…10; singular or ill-conditioned systems produce missing values. Exact duplicate points are collapsed for scale geometry. Dowker costs are (1−cosine)/2; simplex birth is the minimum, over witnesses, of the maximum vertex cost. Exact F2 H0/H1 persistence retains essential classes separately. Diagonal matching uses the L-infinity ground metric; essential-count mismatches stay unavailable rather than being silently capped. Scale-PH computation can use the smaller source/witness dual; the exported relation and identities remain unchanged.

Temporal nodes are K_t → K_t∪K_(t+1) ← K_(t+1), using message occurrence IDs rather than replacing each actor with one permanent vertex. Invertible-arrow contraction transports bases; it is not naive collapse of equal Betti dimensions. All 5,490 reconstructed barcodes match node Betti dimensions. Additional checks cover 40 random rectangular Dowker duality cases, 50 random zigzag contraction cases, a known square cycle, single-witness simplices, essential mismatch handling, diagram-distance identities and the exact two-point magnitude formula. All 65,250 exported cutoff states passed the H0 dual/source connectivity check. These verify mathematics and implementation, not semantic correctness of embeddings.

The source is OlympiadBench official English competition mathematics, original ID 1606, row 0. The dataset revision observed at collection is recorded; the viewer response was not revision-pinned, so exact response and archive hashes are retained rather than claiming strict revision reproducibility. Six runs and frozen embeddings are supplied. No paid API calls are needed to inspect or recompute this packet.

Dowker duality reference: https://arxiv.org/abs/1608.05432. The theorem justifies choosing the smaller computational side; it does not justify interpreting topology as progress.

## What this supports and what to do next

Keep three separate outputs: **observable revision**, **coordination/repetition**, and **verified task progress**. The current metrics support the first two. The third requires evidence checks outside semantic proximity.

For a subsequent discrimination test, collect verified repairs alongside restatement and invalid-but-new reasoning. Label actual proof changes and their validity independently, blind to geometry. Preserve question-constraint evidence, reviewer feedback provenance and actual visibility. Include more than one problem, split evaluation by problem and whole run, and compare simple text/repetition/count/coverage baselines against magnitude, PH, temporal support and their combinations. Report the added value of each feature group on held-out runs, with uncertainty; do not split overlapping snapshots into training and test data.

The most promising operational use now is to flag **continued claims of resolution plus persistent feedback overlap without verified new evidence** for inspection. It is a review aid grounded in content checks, not an autonomous correctness score. This corpus demonstrates why that distinction is necessary.
