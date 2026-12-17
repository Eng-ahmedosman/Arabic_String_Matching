# Experimental results — Exact string matching on Arabic and English

## Data validation and experimental setup

- Validated 13,824 runtime rows, 1,536 process-memory rows, 1,536 main/scaling summary rows and 3,456 ablation timings. Recomputed all medians and IQRs; they match the exported summaries. The runtime SHA-256 matches the recorded value.
- 250 prepared Wikipedia articles per language; 30 eligible articles per language selected with a fixed pseudorandom order (seed 20261201). Each has two present patterns (4 and 8 code points) and one absent pattern (8 code points). The scaling experiment uses 6 nested prefixes (10k to 1M code points) per language; those are not independent observations.
- GCC 16.2.0 (MSYS2 UCRT64), C++20, -O3 -DNDEBUG, Windows 11; 16 logical CPUs. CPU identifier: Intel64 Family 6 Model 141 Stepping 1, GenuineIntel.
- One warm-up and nine measured repetitions. Timing includes pattern preprocessing, search and materialized result; excludes text I/O, UTF-8 decoding, reference verification and final result destruction. Matches, including overlaps, were checked against a reference. std_find refers to std::string::find for bytes and std::u32string::find for code points.
- Primary unit of inference: article, not timing repetition. For each algorithm and representation, the three per-pattern medians are combined by geometric mean. Ranking uses the median of those 30 article values. Paired two-sided Wilcoxon signed-rank tests use article log-time differences. Holm adjustments are applied separately to the 24 algorithm-pair, 8 representation, and 2 ablation comparisons; significance threshold 0.05. Speedups are medians of article-paired ratios, not ratios of grand medians.

## Answer to the research question

Yes, the observed ranking differs by language and representation. BMH is the fastest of the four methods on Arabic UTF-8 bytes (25/30 article wins); the standard-library find is fastest on Arabic code points and both English representations (30/30 wins each). BMH is significantly faster than the library baseline on Arabic bytes (median paired speedup 2.20×, Holm-adjusted p = 6.98e-5), whereas KMP versus BMH does not differ significantly on English in either representation. These findings describe the sampled single-pattern workload, not a causal effect of language alone.
Code-point search was significantly faster than byte search for every method on Arabic; in English, Aho–Corasick did not differ significantly, KMP and BMH differed only modestly, and library find favored bytes. This suggests that character representation and library implementation strongly influence the observed rankings. UTF-8 Arabic uses multi-byte encodings; converting to code points reduces the number of search symbols, but uses wider storage and excludes conversion cost.
The dense BMH byte table improves median paired runtime by 2.29× for Arabic and 1.97× for English (both Holm p < 0.001), consistent with avoiding hash-table lookups. This is an engineering ablation, not proof of universal improvement. Empirical scaling slopes range approximately 0.98–1.14, consistent with near-linear growth at fixed pattern length on these prefixes. Process-level memory medians are close across algorithms and are dominated by input/process overhead; do not infer precise auxiliary memory rankings from them.

## Main results

| Language | Representation | Algorithm | Rank | Median (ms) | Wins / 30 |
| --- | --- | --- | --- | --- | --- |
| ar | code_points | std_find | 1 | 0.008527 | 30 |
| ar | code_points | BMH | 2 | 0.013894 | 0 |
| ar | code_points | KMP | 3 | 0.017467 | 0 |
| ar | code_points | Aho-Corasick | 4 | 0.054183 | 0 |
| ar | utf8_bytes | BMH | 1 | 0.033505 | 25 |
| ar | utf8_bytes | std_find | 2 | 0.041756 | 5 |
| ar | utf8_bytes | KMP | 3 | 0.068414 | 0 |
| ar | utf8_bytes | Aho-Corasick | 4 | 0.174290 | 0 |
| en | code_points | std_find | 1 | 0.012274 | 30 |
| en | code_points | KMP | 2 | 0.028150 | 0 |
| en | code_points | BMH | 3 | 0.033299 | 0 |
| en | code_points | Aho-Corasick | 4 | 0.090206 | 0 |
| en | utf8_bytes | std_find | 1 | 0.003946 | 30 |
| en | utf8_bytes | KMP | 2 | 0.028591 | 0 |
| en | utf8_bytes | BMH | 3 | 0.029054 | 0 |
| en | utf8_bytes | Aho-Corasick | 4 | 0.089291 | 0 |

The overall ranking is conditional on this single-pattern workload, not a general ranking of all possible string matching workloads. See `tables/paired_algorithm_wilcoxon.csv` for every adjusted pairwise p-value and paired speedup.

## Bytes versus code points

| Language | Algorithm | Bytes / code-point time | Holm p |
| --- | --- | --- | --- |
| ar | Aho-Corasick | 3.098× | 1.49e-08 |
| ar | BMH | 1.974× | 1.49e-08 |
| ar | KMP | 3.504× | 1.49e-08 |
| ar | std_find | 7.671× | 1.49e-08 |
| en | Aho-Corasick | 0.999× | 0.716 |
| en | BMH | 0.968× | 0.00103 |
| en | KMP | 1.010× | 0.0477 |
| en | std_find | 0.403× | 1.49e-08 |

Values above 1 favor code points; values below 1 favor bytes. Decoding was excluded: these are comparisons of already prepared representations, not end-to-end text conversion costs.

## Scaling and theoretical link

| Language | Representation | Algorithm | Slope | R² |
| --- | --- | --- | --- | --- |
| ar | code_points | Aho-Corasick | 1.002 | 1.000 |
| ar | code_points | BMH | 1.014 | 0.999 |
| ar | code_points | KMP | 1.000 | 1.000 |
| ar | code_points | std_find | 1.041 | 0.999 |
| ar | utf8_bytes | Aho-Corasick | 0.993 | 1.000 |
| ar | utf8_bytes | BMH | 1.017 | 0.999 |
| ar | utf8_bytes | KMP | 0.997 | 1.000 |
| ar | utf8_bytes | std_find | 0.993 | 1.000 |
| en | code_points | Aho-Corasick | 0.990 | 1.000 |
| en | code_points | BMH | 1.090 | 0.997 |
| en | code_points | KMP | 1.000 | 1.000 |
| en | code_points | std_find | 1.006 | 1.000 |
| en | utf8_bytes | Aho-Corasick | 0.982 | 0.999 |
| en | utf8_bytes | BMH | 1.068 | 0.998 |
| en | utf8_bytes | KMP | 0.989 | 0.999 |
| en | utf8_bytes | std_find | 1.142 | 0.994 |

With a fixed pattern, KMP is linear in input length. BMH has worst-case O(nm), which also scales linearly in n when m is fixed; its skips depend on the pattern and text. Aho–Corasick scans in approximately linear time for a fixed automaton plus output, subject to transition costs. The standard-library baseline is implementation-dependent. The slopes summarize a single nested-prefix series per language; they do not establish asymptotic bounds or statistical independence.

## Ablation: BMH shift-table representation

| Language | Median speedup | Q1 | Q3 | Holm p |
| --- | --- | --- | --- | --- |
| ar | 2.291× | 2.175 | 2.896 | 3.73e-09 |
| en | 1.974× | 1.730 | 2.323 | 3.73e-09 |

The ablation changes only the byte-alphabet shift-table storage and lookup: unordered_map versus a fixed 256-entry array. It uses the same workloads, pattern sizes, match semantics and compiler flags. It does not imply the dense table is preferable for all Unicode alphabets or that BMH is universally fastest.

## Memory

The separate Windows memory runs report process peak working set and peak private commit in bytes. These include process startup, input storage, decoding preparation, and materialized outputs, not isolated algorithm auxiliary memory. See `tables/memory_summary.csv` and the memory scaling figure. The original heap-instrumentation run failed and is excluded.

## Instance analysis (illustrative observed extremes, not typical effects)

- ar_article_0184 (2004), ar/utf8_bytes, absent_8, 6,024 code points, 0 matches: BMH 0.006100 ms vs KMP 0.026400 ms (4.33×).
- en_article_0158 (Atom), en/utf8_bytes, present_8, 51,257 code points, 1 matches: std_find 0.001600 ms vs BMH 0.085200 ms (53.25×).
- ar_article_0201 (سلالة العلويين الفيلاليين الحاكمة), ar/code_points, absent_8, 9,667 code points, 0 matches: std_find 0.003200 ms vs Aho-Corasick 0.044100 ms (13.78×).

These cases motivate examining text length, byte representation, skip opportunities, match frequency and constant-factor costs. They were selected for illustration after observing the data and are not independent evidence of a general mechanism.

## Limitations and interpretation

- Wikipedia samples come from dated first shards and eligible article selection; they are not probability samples of all Arabic/English writing. Arabic and English articles are not translations or length-matched; language comparison is descriptive and may reflect content, alphabet, lengths, pattern frequencies and corpus selection.
- The text cleaner approximates plain text; markup can remain. No canonical Unicode normalization or diacritic stripping was performed. Code points are not grapheme clusters.
- Aho–Corasick was tested with one pattern. Its multi-pattern advantage cannot be evaluated from these results.
- Hardware, compiler and flags are recorded but measurements represent one machine. No published same-instance timing replication is available in this bundle. The library baseline is the actual libstdc++ find, not a claim of universal state-of-the-art performance.
- No parameters were tuned on test data; the BMH ablation is a controlled engineering variant, not part of the main ranking. The result is limited to UTF-8 bytes.
- Full project paper, related-work citations, repository and README reproducibility plan remain separate deliverables.

## Figures and supporting files

Five figures are in plots/; the full pairwise comparisons, pattern-level tables, empirical slopes, article-level data and memory summaries are in tables/.
