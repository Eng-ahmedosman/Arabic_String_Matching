# Exact String Matching on Arabic UTF-8 Text

Algorithms course project — Faculty of Artificial Intelligence, Kafrelsheikh University.

This C++20 study compares KMP, Boyer–Moore–Horspool (BMH), Aho–Corasick and the C++ standard-library find on Arabic and English Wikipedia text, represented as UTF-8 bytes or Unicode code points. All overlapping exact matches are retained.

## Reproduce the reported paper results

**Prerequisites:** standard CPython 3.12 (a normal CPython distribution is recommended for the scientific packages), and install the pinned dependencies once:

```sh
python -m pip install -r requirements.txt
```

Then, from the repository root, run **one command**:

```sh
python reproduce.py
```

This verifies the original archive SHA-256, independently recalculates medians, IQRs, paired Wilcoxon tests with Holm correction and the ablation, checks all 11 analysis CSVs against frozen reference tables, and regenerates all seven numbered paper tables and five figures. The original data are never overwritten; choose `--output reproduced_again` for a second run.

Output:
- `reproduced/paper_tables/`: seven numbered CSV tables and a readable Markdown file (Table 1 contains the theoretical specifications; Tables 2–7 come from evidence).
- `reproduced/tables/`: eleven detailed analytical tables.
- `reproduced/plots/`: five figures, including four used in the draft and an additional representation-speedup figure.
- `reproduced/analysis_report.md`: calculated summaries and methodological interpretation.

The workflow `.github/workflows/reproduce.yml` compiles the correctness tests and regenerates these results in GitHub Actions without downloading the full corpora. Use the **Actions** tab to obtain the run artifact after a successful workflow. Replaying archived observations is deterministic statistical reproduction; it is **not** a claim of independently remeasuring the paper's timings.

## Build and test C++

Use GCC with C++20 and CMake 3.20 or newer.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

## Fresh experiment (optional, Windows/MSYS2 UCRT64)

The reported measurements use GCC 16.2.0, C++20, -O3 -DNDEBUG, Windows 11, one warm-up and nine measured repetitions. There are 192 workloads, 13,824 timed observations, 1,536 separate process-memory runs, and 3,456 BMH ablation timings.

To **remeasure**, use the existing project folder containing `datasets/arabic/wikipedia/prepared` and `datasets/english/wikipedia/prepared`. Run the following in MSYS2 UCRT64, using its Python and C++ toolchain:

```sh
python run_fresh.py --dataset-root "/path/to/original/Arabic_String_Matching"
```

Alternatively use `--download` to stream the exact dated Wikimedia dumps when the original local data are missing; install mwparserfromhell 0.7.3 beforehand. This requires the snapshots to still be available and may take time. On UCRT64, the pure-Python parser installation can use `WITH_EXTENSION=0 python -m pip install mwparserfromhell==0.7.3`. The fresh run recreates the frozen 192 workload inputs, verifies article revision manifests and lengths and match counts, compiles all four tests and the timing binary, runs the separate successful Windows process-memory procedure (never the failed heap tracker), and executes the BMH ablation. Outputs go in a new `runs/<timestamp>/` folder. To analyze fresh results:

```sh
python scripts/analyze_results.py runs/<timestamp>/results/analysis_bundle.zip runs/<timestamp>/analysis
```

Use CPython 3.12 with the pinned analysis dependencies for the analysis command. Fresh timings are hardware-dependent and should be interpreted separately; the frozen archive remains the source of the paper's original numbers. The fresh end-to-end Windows execution must be checked on the authors' machine.

## Repository layout

| Location | Contents |
|---|---|
| `include/`, `src/` | Three algorithms and validated UTF-8 decoder |
| `tests/` | Four correctness test executables |
| `benchmarks/` | Pilot and research benchmark C++ sources, Windows memory worker and BMH ablation |
| `scripts/` | Corpus preparation, timed-run recovery, ablation, analysis and paper-table generation |
| `evidence/analysis_bundle.zip` | Original archived measurements, workload manifest, original environment metadata, and dataset revision manifests |
| `evidence/reference_tables/` | Frozen numerical outputs used for replay validation |
| `DATA_PROVENANCE.md` | Exact snapshots, attribution and data constraints |
| `reproduce.py`, `run_fresh.py` | Archived replay and new experiment entry points |

## Interpretation and limitations

The original sample favored BMH on Arabic bytes and standard-library find in the other three language/representation conditions. Every method was significantly faster on Arabic code points when decoding was excluded; a dense byte-alphabet table accelerated the BMH variant. These are single-pattern results from one machine, one compiler/library combination, and convenience samples (not length-matched translations). Process memory includes input and process overhead, not isolated algorithm allocation. No Unicode normalization, grapheme segmentation, or case folding is performed. The original failed heap tracker is retained only as historical source evidence; its results are excluded.

AI assistance was used for development/debugging, organizing analysis and drafting documentation; authors are responsible for verifying code, data, interpretation and their actual contributions.

See [DATA_PROVENANCE.md](DATA_PROVENANCE.md) for dataset attribution. The repository is an educational research artifact; no code license is asserted without the authors' approval.
