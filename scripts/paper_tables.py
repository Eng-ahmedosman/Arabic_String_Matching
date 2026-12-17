"""Generate Tables 1–7 of the draft from evidence, preserving displayed rounding.
Table 1 is a theoretical specification; the remaining tables are data-derived.
"""
from __future__ import annotations
import csv
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ALGOS = ["KMP", "BMH", "Aho-Corasick", "std_find"]
LANG = {"ar": "Arabic", "en": "English"}
REP = {"utf8_bytes": "bytes", "code_points": "code points"}
NAME = {"std_find":"find","Aho-Corasick":"Aho"}

def load_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

def emit(bundle: Path, analysis: Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    ts = analysis / "tables"
    with ZipFile(bundle) as z:
        def archived_csv(path):
            return list(csv.DictReader(z.read(path).decode("utf-8").splitlines()))
        main = archived_csv("results/benchmark_final/runtime.csv")
        memory = archived_csv("results/benchmark_final/memory_process.csv")
        ablate = archived_csv("results/ablation_bmh/ablation_runtime.csv")
        workloads = [line.split("\t") for line in z.read("results/benchmark_final/workload.tsv").decode("utf-8").splitlines()]
        meta = json.loads(z.read("results/benchmark_final/environment_recovered.json"))
        manifest = {lang:archived_csv(f"datasets/{folder}/wikipedia/prepared/manifest.csv")
                    for lang,folder in [("ar","arabic"),("en","english")]}
    rows = {}
    rows[1] = ("Algorithmic complexity (excluding output storage)",
              ["Method","Pattern setup","Search","Auxiliary state"],[
        ["KMP","O(m)","O(n)","O(m)"],
        ["BMH hash","Expected O(m)","O(nm) worst case","O(k) entries"],
        ["Aho-Corasick","Trie/links; depends on transitions","O(n+z), expected lookup","O(M) nodes/edges"],
        ["Library find","Library-dependent","Library-dependent","Library-dependent"]])
    rows[2] = ("Prepared article corpora (excluding separators)",["Language","Articles","Article code points","Dump date"],
        [[LANG[l],str(len(m)),f"{sum(int(r['code_points']) for r in m):,}", "2026-12-01"] for l,m in manifest.items()])
    groups = Counter(w[2] for w in workloads)
    assert groups=={"main":180,"scaling":12}
    n=len(workloads); reps=int(meta["repetitions"])
    representations=len({r["representation"] for r in main}); algorithms=len({r["algorithm"] for r in main})
    variants=len({r["variant"] for r in ablate})
    assert len(main)==n*representations*algorithms*reps
    assert len(memory)==n*representations*algorithms
    assert len(ablate)==n*variants*reps
    rows[3] = ("Experimental factors and measurement counts",["Factor","Levels / values"],[
        ["Language","Arabic, English"],["Representation","UTF-8 bytes; Unicode code points"],
        ["Method","KMP, BMH (hash), Aho-Corasick, library find"],
        ["Workload",f"{groups['main']} main + {groups['scaling']} scaling = {n}"],
        ["Runtime",f"{reps} repetitions: {n} × {representations} × {algorithms} × {reps} = {len(main):,}"],
        ["Process memory",f"{n} × {representations} × {algorithms} = {len(memory):,} fresh processes"],
        ["BMH byte ablation",f"{n} × {variants} variants × {reps} = {len(ablate):,} timings"]])
    rank=load_csv(ts/"main_rankings.csv")
    tab=[]
    for l in ["ar","en"]:
        for r in ["utf8_bytes","code_points"]:
            rec={v["algorithm"]:v for v in rank if v["language"]==l and v["representation"]==r}
            wins="; ".join(f"{NAME.get(a,a)} {v['wins']}" for a,v in rec.items() if int(v["wins"]))
            tab.append([f"{LANG[l]} {REP[r]}"]+[f"{float(rec[a]['median_article_ms'])*1000:.3f}" for a in ALGOS]+[wins])
    rows[4]=("Median article geometric mean runtimes (microseconds) and wins",
               ["Language / representation","KMP","BMH","Aho-Corasick","Library find","Winner(s)"],tab)
    def pvalue(r,key="p_holm"):
        p=float(r[key])
        return f"{p:.3g}"+("*" if p<.05 else "")
    rr=load_csv(ts/"representation_wilcoxon.csv")
    tab=[]
    for a in ALGOS:
        rec={r["language"]:r for r in rr if r["algorithm"]==a}
        tab.append(["Library find" if a=="std_find" else a]+[x for l in ["ar","en"] for x in
            [f"{float(rec[l]['median_speedup_code_points_over_bytes']):.3f}",pvalue(rec[l])]])
    rows[5]=("Median paired byte-time / code-point-time ratio; adjusted p (* significant)",
        ["Method","Arabic ratio","Arabic p","English ratio","English p"],tab)
    rows[6]=("BMH byte-table ablation; paired speedup, IQR and Holm-adjusted p",
        ["Language","Speedup","Q1–Q3","Adjusted p"],
        [[LANG[r["language"]],f"{float(r['median_speedup_dense_over_hash']):.3f}×",
          f"{float(r['q1_speedup']):.3f}–{float(r['q3_speedup']):.3f}",pvalue(r)]
         for r in load_csv(ts/"ablation_wilcoxon.csv")])
    def fmt_time(v):
        return f"{float(v)*1000:.1f}"
    rows[7]=("Illustrative observed cases (microseconds, selected after examining data)",
        ["Article / representation","Case; code points; hits","Compared runtime","Ratio"],
        [[f"{r['instance']} / {REP[r['representation']]}",f"{r['pattern_case'].replace('_',' ').capitalize()}; {int(r['code_points']):,}; {r['matches']}",
          f"{NAME.get(r['faster'],r['faster'])} {fmt_time(r['fast_ms'])}; {NAME.get(r['slower'],r['slower'])} {fmt_time(r['slow_ms'])}",
          f"{float(r['observed_speedup']):.2f}×"] for r in load_csv(ts/"illustrative_cases.csv")])
    output=["# Paper tables 1–7","",
            "Table 1 states theory, not experimental data. Tables 2–7 regenerate from the supplied evidence. "
            "Rounding and scientific notation may differ typographically from the PDF.",""]
    for num,(caption,header,data) in rows.items():
        with (destination/f"table_{num}.csv").open("w",encoding="utf-8",newline="") as out:
            w=csv.writer(out);w.writerow(header);w.writerows(data)
        output += [f"## Table {num}. {caption}","","| "+" | ".join(header)+" |",
                   "| "+" | ".join("---" for _ in header)+" |"]
        output += ["| "+" | ".join(row)+" |" for row in data]+[""]
    (destination/"paper_tables.md").write_text("\n".join(output),encoding="utf-8")
    print("Generated all seven paper tables.")
