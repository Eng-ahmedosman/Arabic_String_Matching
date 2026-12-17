# Paper tables 1–7

Table 1 states theory, not experimental data. Tables 2–7 regenerate from the supplied evidence. Rounding and scientific notation may differ typographically from the PDF.

## Table 1. Algorithmic complexity (excluding output storage)

| Method | Pattern setup | Search | Auxiliary state |
| --- | --- | --- | --- |
| KMP | O(m) | O(n) | O(m) |
| BMH hash | Expected O(m) | O(nm) worst case | O(k) entries |
| Aho-Corasick | Trie/links; depends on transitions | O(n+z), expected lookup | O(M) nodes/edges |
| Library find | Library-dependent | Library-dependent | Library-dependent |

## Table 2. Prepared article corpora (excluding separators)

| Language | Articles | Article code points | Dump date |
| --- | --- | --- | --- |
| Arabic | 250 | 5,963,916 | 2026-12-01 |
| English | 250 | 7,634,303 | 2026-12-01 |

## Table 3. Experimental factors and measurement counts

| Factor | Levels / values |
| --- | --- |
| Language | Arabic, English |
| Representation | UTF-8 bytes; Unicode code points |
| Method | KMP, BMH (hash), Aho-Corasick, library find |
| Workload | 180 main + 12 scaling = 192 |
| Runtime | 9 repetitions: 192 × 2 × 4 × 9 = 13,824 |
| Process memory | 192 × 2 × 4 = 1,536 fresh processes |
| BMH byte ablation | 192 × 2 variants × 9 = 3,456 timings |

## Table 4. Median article geometric mean runtimes (microseconds) and wins

| Language / representation | KMP | BMH | Aho-Corasick | Library find | Winner(s) |
| --- | --- | --- | --- | --- | --- |
| Arabic bytes | 68.414 | 33.505 | 174.290 | 41.756 | BMH 25; find 5 |
| Arabic code points | 17.467 | 13.894 | 54.183 | 8.527 | find 30 |
| English bytes | 28.591 | 29.054 | 89.291 | 3.946 | find 30 |
| English code points | 28.150 | 33.299 | 90.206 | 12.274 | find 30 |

## Table 5. Median paired byte-time / code-point-time ratio; adjusted p (* significant)

| Method | Arabic ratio | Arabic p | English ratio | English p |
| --- | --- | --- | --- | --- |
| KMP | 3.504 | 1.49e-08* | 1.010 | 0.0477* |
| BMH | 1.974 | 1.49e-08* | 0.968 | 0.00103* |
| Aho-Corasick | 3.098 | 1.49e-08* | 0.999 | 0.716 |
| Library find | 7.671 | 1.49e-08* | 0.403 | 1.49e-08* |

## Table 6. BMH byte-table ablation; paired speedup, IQR and Holm-adjusted p

| Language | Speedup | Q1–Q3 | Adjusted p |
| --- | --- | --- | --- |
| Arabic | 2.291× | 2.175–2.896 | 3.73e-09* |
| English | 1.974× | 1.730–2.323 | 3.73e-09* |

## Table 7. Illustrative observed cases (microseconds, selected after examining data)

| Article / representation | Case; code points; hits | Compared runtime | Ratio |
| --- | --- | --- | --- |
| ar_article_0184 / bytes | Absent 8; 6,024; 0 | BMH 6.1; KMP 26.4 | 4.33× |
| en_article_0158 / bytes | Present 8; 51,257; 1 | find 1.6; BMH 85.2 | 53.25× |
| ar_article_0201 / code points | Absent 8; 9,667; 0 | find 3.2; Aho 44.1 | 13.78× |
