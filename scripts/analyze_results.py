"""Reproduce analysis from analysis_bundle.zip; usage: python analyze_results.py input.zip output_dir."""
from __future__ import annotations
import argparse, hashlib, itertools, json, platform
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd
import scipy
from scipy.stats import wilcoxon
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ALG=["KMP","BMH","Aho-Corasick","std_find"]
REP=["utf8_bytes","code_points"]
LANG=["ar","en"]
KEY=["instance","language","group","pattern_case","representation","algorithm"]
COLORS={"KMP":"#2563EB","BMH":"#00876C","Aho-Corasick":"#D97706","std_find":"#7C3AED"}
LABEL={"ar":"Arabic","en":"English","utf8_bytes":"UTF-8 bytes","code_points":"Code points","std_find":"string::find*"}
plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"figure.dpi":140,"savefig.dpi":180,"font.family":"DejaVu Sans"})

def holm(p):
    p=np.asarray(p,float); order=np.argsort(p); adj=np.empty_like(p)
    adj[order]=np.minimum(1,np.maximum.accumulate((len(p)-np.arange(len(p)))*p[order]))
    return adj

def paired(a,b):
    # Wilcoxon on log-ratios, with articles (not repetitions) as paired units.
    d=np.log(a)-np.log(b)
    p=1.0 if np.all(d==0) else float(wilcoxon(d,alternative="two-sided",method="auto").pvalue)
    return float(np.median(b/a)),p

def saveplot(fig,path):
    fig.savefig(path,bbox_inches="tight",facecolor="white")
    plt.close(fig)

def table(df,cols,formats=None):
    formats=formats or {}
    lines=["| "+" | ".join(cols)+" |","| "+" | ".join(["---"]*len(cols))+" |"]
    for vals in df.itertuples(index=False,name=None):
        row=[formats.get(c,str)(v) for c,v in zip(cols,vals)]
        lines.append("| "+" | ".join(row)+" |")
    return "\n".join(lines)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("bundle",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    out=args.output; plots=out/"plots";tables=out/"tables"
    plots.mkdir(parents=True,exist_ok=True);tables.mkdir(exist_ok=True)
    with ZipFile(args.bundle) as z:
        base="results/benchmark_final/"
        runtime=pd.read_csv(z.open(base+"runtime.csv"))
        s=pd.read_csv(z.open(base+"summary.csv"))
        mem=pd.read_csv(z.open(base+"memory_process.csv"))
        meta=json.load(z.open(base+"environment_recovered.json"))
        raw_a=pd.read_csv(z.open("results/ablation_bmh/ablation_runtime.csv"))
        ab=pd.read_csv(z.open("results/ablation_bmh/ablation_summary.csv"))
        assert hashlib.sha256(z.read(base+"runtime.csv")).hexdigest()==meta["runtime_sha256"]
        manifest={lang:pd.read_csv(z.open("datasets/"+folder+"/wikipedia/prepared/manifest.csv"))
                  for lang,folder in [("ar","arabic"),("en","english")]}
    assert len(runtime)==13824 and len(s)==len(mem)==1536 and len(raw_a)==3456 and len(ab)==384
    assert not runtime.duplicated(KEY+["repeat"]).any() and not s.duplicated(KEY).any()
    assert (runtime.elapsed_ms>0).all() and (s.median_ms>0).all()
    check=runtime.groupby(KEY).elapsed_ms.agg(median="median",q1=lambda x:x.quantile(.25),q3=lambda x:x.quantile(.75),n="count").reset_index()
    joined=s.merge(check,on=KEY,validate="one_to_one")
    assert (joined.n==9).all() and np.allclose(joined.median_ms,joined["median"],atol=5e-9,rtol=0)
    assert np.allclose(joined.iqr_ms,joined.q3-joined.q1,atol=5e-9,rtol=0)
    akey=KEY[:4]+["variant"]
    ac=raw_a.groupby(akey).elapsed_ms.agg(median="median",q1=lambda x:x.quantile(.25),q3=lambda x:x.quantile(.75),n="count").reset_index()
    aj=ab.merge(ac,on=akey,validate="one_to_one")
    assert (aj.n==9).all() and np.allclose(aj.median_ms,aj["median"],atol=5e-9,rtol=0)
    assert np.allclose(aj.iqr_ms,aj.q3-aj.q1,atol=5e-9,rtol=0)
    assert (s.groupby(KEY[:4]).matches.nunique()==1).all()
    assert (s.peak_working_set_after_bytes>=s.peak_working_set_before_bytes).all()
    assert (s.peak_private_commit_after_bytes>=s.peak_private_commit_before_bytes).all()
    assert (s.peak_working_set_after_bytes>0).all()
    mem_fields=[c for c in mem.columns if c.endswith("_bytes")]
    sm=s.merge(mem,on=KEY,validate="one_to_one",suffixes=("_summary","_raw"))
    for c in mem_fields:
        assert (sm[c+"_summary"]==sm[c+"_raw"]).all()
    assert all(len(m)==250 for m in manifest.values())
    # Independent unit = sampled article; three patterns collapsed using geometric mean.
    main=s[s.group=="main"].copy()
    main["log_ms"]=np.log(main.median_ms)
    ag=(main.groupby(["instance","language","representation","algorithm"],as_index=False).log_ms.mean())
    ag["geomean_ms"]=np.exp(ag.log_ms)
    wide=ag.pivot(index=["instance","language","representation"],columns="algorithm",values="geomean_ms").reset_index()
    wide["winner"]=wide[ALG].idxmin(axis=1)
    rank=[]
    comparisons=[]
    for (lang,rep),g in wide.groupby(["language","representation"]):
        assert len(g)==30
        for algo in ALG:
            rank.append({"language":lang,"representation":rep,"algorithm":algo,"median_article_ms":g[algo].median(),
                         "q1_article_ms":g[algo].quantile(.25),"q3_article_ms":g[algo].quantile(.75),
                         "wins":int((g.winner==algo).sum()),"n_articles":len(g)})
        for a,b in itertools.combinations(ALG,2):
            speed,pv=paired(g[a].to_numpy(),g[b].to_numpy())
            comparisons.append(dict(language=lang,representation=rep,first=a,second=b,
                                    median_speedup_first_over_second=speed,p_raw=pv,n_articles=len(g)))
    rank=pd.DataFrame(rank)
    rank["rank"]=rank.groupby(["language","representation"]).median_article_ms.rank(method="min").astype(int)
    rank=rank.sort_values(["language","representation","rank"])
    comparisons=pd.DataFrame(comparisons)
    comparisons["p_holm"]=holm(comparisons.p_raw)
    comparisons["significant_0_05"]=comparisons.p_holm<.05
    # Representation paired at article+algorithm; direction bytes/code-points.
    rw=ag.pivot(index=["instance","language","algorithm"],columns="representation",values="geomean_ms").reset_index()
    repr_rows=[]
    for (lang,algo),g in rw.groupby(["language","algorithm"]):
        speed,pv=paired(g.code_points.to_numpy(),g.utf8_bytes.to_numpy())
        repr_rows.append(dict(language=lang,algorithm=algo,median_speedup_code_points_over_bytes=speed,
                              p_raw=pv,n_articles=len(g)))
    repr_stats=pd.DataFrame(repr_rows)
    repr_stats["p_holm"]=holm(repr_stats.p_raw)
    repr_stats["significant_0_05"]=repr_stats.p_holm<.05
    # Ablation: same article, same three patterns, paired variants.
    abmain=ab[ab.group=="main"].copy()
    abmain["log_ms"]=np.log(abmain.median_ms)
    aa=abmain.groupby(["instance","language","variant"],as_index=False).log_ms.mean()
    aa["ms"]=np.exp(aa.log_ms)
    aw=aa.pivot(index=["instance","language"],columns="variant",values="ms").reset_index()
    aw["speedup"]=aw.hash_table/aw.dense_array_256
    abstats=[]
    for lang,g in aw.groupby("language"):
        speed,pv=paired(g.dense_array_256.to_numpy(),g.hash_table.to_numpy())
        abstats.append(dict(language=lang,median_speedup_dense_over_hash=speed,
                            q1_speedup=g.speedup.quantile(.25),q3_speedup=g.speedup.quantile(.75),
                            p_raw=pv,n_articles=len(g)))
    abstats=pd.DataFrame(abstats)
    abstats["p_holm"]=holm(abstats.p_raw)
    abstats["significant_0_05"]=abstats.p_holm<.05
    # Patterns: descriptive, no treating related cases as independent.
    pattern=main.groupby(["language","representation","pattern_case","algorithm"],as_index=False).median_ms.median()
    pattern["rank"]=pattern.groupby(["language","representation","pattern_case"]).median_ms.rank(method="min").astype(int)
    scaling=s[s.group=="scaling"].copy()
    slopes=[]
    for (lang,rep,algo),g in scaling.groupby(["language","representation","algorithm"]):
        x=np.log(g.input_code_points);y=np.log(g.median_ms)
        slope,intercept=np.polyfit(x,y,1); pred=intercept+slope*x
        r2=1-((y-pred)**2).sum()/((y-y.mean())**2).sum()
        slopes.append(dict(language=lang,representation=rep,algorithm=algo,empirical_log_log_slope=slope,r_squared=r2))
    slopes=pd.DataFrame(slopes)
    memory=main.groupby(["language","representation","algorithm"],as_index=False).agg(
        median_peak_working_set_bytes=("peak_working_set_after_bytes","median"),
        median_peak_private_commit_bytes=("peak_private_commit_after_bytes","median"),
        median_before_working_set_bytes=("working_set_before_bytes","median"))
    # Article-level main median times by strata.
    for name,df in [("main_rankings",rank),("paired_algorithm_wilcoxon",comparisons),
                    ("representation_wilcoxon",repr_stats),("ablation_wilcoxon",abstats),
                    ("pattern_breakdown",pattern),("scaling_slopes",slopes),("memory_summary",memory),
                    ("article_aggregates",ag),("scaling_results",scaling),("ablation_article_ratios",aw)]:
        df.to_csv(tables/(name+".csv"),index=False)
    # Figure 1: each bar is a median across 30 article-level geometric means.
    fig,axes=plt.subplots(2,2,figsize=(10.6,6.8),sharex=True)
    for i,lang in enumerate(LANG):
        for j,rep in enumerate(REP):
            ax=axes[i,j]; g=rank[(rank.language==lang)&(rank.representation==rep)].set_index("algorithm").loc[ALG]
            values=g.median_article_ms.to_numpy()*1000
            q1=g.q1_article_ms.to_numpy()*1000; q3=g.q3_article_ms.to_numpy()*1000
            for k,algo in enumerate(ALG):
                ax.errorbar(values[k],k,xerr=[[values[k]-q1[k]],[q3[k]-values[k]]],
                            fmt="o",color=COLORS[algo],capsize=3,ms=7,lw=1.7)
            ax.set_yticks(range(4),[LABEL.get(x,x) for x in ALG]);ax.invert_yaxis()
            ax.set_xscale("log");ax.set_xlim(rank.q1_article_ms.min()*650,rank.q3_article_ms.max()*1600)
            for k,v in enumerate(values):ax.text(q3[k]*1.10,k,f"{v:.1f}",va="center",fontsize=9)
            ax.set_title(f"{LABEL[lang]} · {LABEL[rep]}",loc="left",weight="bold")
            ax.set_xlabel("Median article time (µs, log scale)");ax.grid(axis="x",alpha=.18)
    fig.suptitle("Exact string matching: runtime by language and representation",weight="bold",fontsize=14)
    fig.text(.01,.01,"30 articles per language; article time = geometric mean of 3 pattern medians; whiskers = article IQR. *std::string::find / std::u32string::find.",fontsize=8)
    fig.tight_layout(rect=[0,.035,1,.95]);saveplot(fig,plots/"01_main_runtime.png")
    # Figure 2: direct speedups instead of separate bars.
    fig,ax=plt.subplots(figsize=(8.5,4.6))
    x=np.arange(4);width=.36
    for idx,lang in enumerate(LANG):
        g=repr_stats[repr_stats.language==lang].set_index("algorithm").loc[ALG]
        v=g.median_speedup_code_points_over_bytes.to_numpy()
        ax.scatter(x+(idx-.5)*width,v,s=65,label=LABEL[lang],color=("#167C80","#D97706")[idx],zorder=3)
        for k,y in enumerate(v):ax.text(x[k]+(idx-.5)*width,y*1.12,f"{y:.2f}×",ha="center",fontsize=8.5)
    ax.axhline(1,color="#334155",ls="--",lw=1);ax.set_yscale("log")
    ax.set_ylim(min(.2,repr_stats.median_speedup_code_points_over_bytes.min()*.7),repr_stats.median_speedup_code_points_over_bytes.max()*1.6)
    ax.set_xticks(x,[LABEL.get(a,a) for a in ALG]);ax.set_ylabel("Bytes time / code-point time (log scale)")
    ax.set_title("Effect of changing the representation",weight="bold");ax.legend(frameon=False)
    fig.text(.1,.01,"Above 1: code points faster; below 1: bytes faster.",fontsize=9)
    fig.tight_layout(rect=[0,.045,1,1]);saveplot(fig,plots/"02_representation_speedup.png")
    # Scaling plots: log-log, identical sizes in code points.
    fig,axes=plt.subplots(2,2,figsize=(10,7.5),sharex=True,sharey=True)
    for i,lang in enumerate(LANG):
        for j,rep in enumerate(REP):
            ax=axes[i,j]
            for algo in ALG:
                g=scaling[(scaling.language==lang)&(scaling.representation==rep)&(scaling.algorithm==algo)].sort_values("input_code_points")
                ax.plot(g.input_code_points,g.median_ms,marker="o",ms=4,color=COLORS[algo],label=LABEL.get(algo,algo))
            ax.set_xscale("log");ax.set_yscale("log");ax.set_title(f"{LABEL[lang]} · {LABEL[rep]}",loc="left",weight="bold")
            ax.grid(True,which="major",alpha=.2);ax.set_xlabel("Input length (code points)");ax.set_ylabel("Median time (ms)")
    handles,labels=axes[0,0].get_legend_handles_labels();fig.legend(handles,labels,loc="upper center",bbox_to_anchor=(.5,.93),ncol=4,frameon=False)
    fig.suptitle("Scaling: six nested input sizes, log-log",weight="bold",fontsize=14,y=.99)
    fig.tight_layout(rect=[0,0,1,.88]);saveplot(fig,plots/"03_scaling_loglog.png")
    # Memory: full process peak; no attribution to auxiliary algorithm memory.
    fig,axes=plt.subplots(2,2,figsize=(10,7),sharex=True,sharey=True)
    for i,lang in enumerate(LANG):
        for j,rep in enumerate(REP):
            ax=axes[i,j]
            for algo in ALG:
                g=scaling[(scaling.language==lang)&(scaling.representation==rep)&(scaling.algorithm==algo)].sort_values("input_code_points")
                ax.plot(g.input_code_points,g.peak_working_set_after_bytes/2**20,marker="o",ms=4,color=COLORS[algo],label=LABEL.get(algo,algo))
            ax.set_xscale("log");ax.set_title(f"{LABEL[lang]} · {LABEL[rep]}",loc="left",weight="bold")
            ax.set_xlabel("Input length (code points)");ax.set_ylabel("Peak working set (MiB)");ax.grid(alpha=.2)
    handles,labels=axes[0,0].get_legend_handles_labels();fig.legend(handles,labels,loc="upper center",bbox_to_anchor=(.5,.92),ncol=4,frameon=False)
    fig.suptitle("Memory scaling: fresh process peak working set",weight="bold",fontsize=14,y=.99)
    fig.text(.01,.01,"Includes process startup, input preparation/decoding, search and results; not isolated auxiliary memory.",fontsize=9)
    fig.tight_layout(rect=[0,.04,1,.87]);saveplot(fig,plots/"04_memory_scaling.png")
    # Ablation distribution per article.
    fig,ax=plt.subplots(figsize=(7.2,4.8))
    vals=[aw.loc[aw.language==lang,"speedup"].to_numpy() for lang in LANG]
    bp=ax.boxplot(vals,patch_artist=True,tick_labels=[LABEL[l] for l in LANG],medianprops={"color":"#0F172A","linewidth":2})
    for item,c in zip(bp["boxes"],["#A7E2D7","#F6D5A0"]):item.set_facecolor(c)
    for i,v in enumerate(vals,1):
        ax.scatter(i+np.linspace(-.09,.09,len(v)),np.sort(v),s=15,color="#475569",alpha=.55)
        ax.text(i+.16,np.median(v),f"{np.median(v):.2f}×",weight="bold",va="center")
    ax.axhline(1,color="#64748B",ls="--");ax.set_ylabel("Hash-table time / dense-array time")
    ax.set_title("BMH ablation: 256-entry byte shift table",weight="bold");ax.grid(axis="y",alpha=.2)
    fig.tight_layout();saveplot(fig,plots/"05_bmh_ablation.png")
    # Concrete examples, selected as illustrative observed maxima and marked as such.
    examples=[]
    casewide=main.pivot(index=KEY[:4]+["representation"],columns="algorithm",values="median_ms").reset_index()
    for lang,rep,fast,slow in [("ar","utf8_bytes","BMH","KMP"),("en","utf8_bytes","std_find","BMH"),("ar","code_points","std_find","Aho-Corasick")]:
        g=casewide[(casewide.language==lang)&(casewide.representation==rep)].copy()
        g["ratio"]=g[slow]/g[fast]
        row=g.loc[g.ratio.idxmax()]
        file=row.instance.split("_",1)[1]+".txt"
        m=manifest[lang];hit=m[m.filename==file]
        title=str(hit.title.iloc[0]) if len(hit) else file
        detail=main[(main.instance==row.instance)&(main.pattern_case==row.pattern_case)&(main.representation==rep)&(main.algorithm==fast)].iloc[0]
        examples.append(dict(instance=row.instance,title=title,language=lang,representation=rep,pattern_case=row.pattern_case,
                             faster=fast,slower=slow,fast_ms=row[fast],slow_ms=row[slow],observed_speedup=row.ratio,
                             code_points=int(detail.input_code_points),matches=int(detail.matches)))
    examples=pd.DataFrame(examples);examples.to_csv(tables/"illustrative_cases.csv",index=False)
    # Report written with precise references to generated tables.
    fmt=lambda x:f"{x:.6f}"
    pf=lambda x:f"{x:.3g}"
    lines=["# Experimental results — Exact string matching on Arabic and English",
           "", "## Data validation and experimental setup",
           "",f"- Validated {len(runtime):,} runtime rows, {len(mem):,} process-memory rows, {len(s):,} main/scaling summary rows and {len(raw_a):,} ablation timings. Recomputed all medians and IQRs; they match the exported summaries. The runtime SHA-256 matches the recorded value.",
           "- 250 prepared Wikipedia articles per language; 30 eligible articles per language selected with a fixed pseudorandom order (seed 20261201). Each has two present patterns (4 and 8 code points) and one absent pattern (8 code points). The scaling experiment uses 6 nested prefixes (10k to 1M code points) per language; those are not independent observations.",
           f"- Compiler: {meta['compiler'].splitlines()[0]}; flags: {' '.join(meta['flags'])}; OS: {meta['os']}; {meta['logical_cpus']} logical CPUs. CPU identifier: {meta['cpu']}.",
           "- One warm-up and nine measured repetitions. Timing includes pattern preprocessing, search and materialized result; excludes text I/O, UTF-8 decoding, reference verification and final result destruction. Matches, including overlaps, were checked against a reference. std_find refers to std::string::find for bytes and std::u32string::find for code points.",
           "- Primary unit of inference: article, not timing repetition. For each algorithm and representation, the three per-pattern medians are combined by geometric mean. Ranking uses the median of those 30 article values. Paired two-sided Wilcoxon signed-rank tests use article log-time differences. Holm adjustments are applied separately to the 24 algorithm-pair, 8 representation, and 2 ablation comparisons; significance threshold 0.05. Speedups are medians of article-paired ratios, not ratios of grand medians.",
           "", "## Answer to the research question", "",
           "Group winners by median article time: "+ "; ".join(
               f"{r.language}/{r.representation}: {r.algorithm} ({r.wins}/{r.n_articles} article wins)"
               for r in rank[rank["rank"]==1].itertuples()) + ". These are descriptive rankings in the sampled single-pattern setting.",
           "Paired representation and algorithm tests are tabulated below and in the full CSVs. "
           "Do not infer a language-only causal effect from these samples. The code-point representation excludes conversion time.",
           "Dense/hash median paired speedups: "+ "; ".join(f"{r.language}: {r.median_speedup_dense_over_hash:.3f}x (Holm p={r.p_holm:.3g})" for r in abstats.itertuples())+
           f". Scaling slopes run from {slopes.empirical_log_log_slope.min():.3f} to {slopes.empirical_log_log_slope.max():.3f}; memory is measured at process level.",
           "", "## Main results", "",
           table(rank[["language","representation","algorithm","rank","median_article_ms","wins"]],["Language","Representation","Algorithm","Rank","Median (ms)","Wins / 30"],{"Median (ms)":fmt}),
           "", "The overall ranking is conditional on this single-pattern workload, not a general ranking of all possible string matching workloads. See `tables/paired_algorithm_wilcoxon.csv` for every adjusted pairwise p-value and paired speedup.",
           "", "## Bytes versus code points", "",
           table(repr_stats[["language","algorithm","median_speedup_code_points_over_bytes","p_holm"]],["Language","Algorithm","Bytes / code-point time","Holm p"],{"Bytes / code-point time":lambda x:f"{x:.3f}×","Holm p":pf}),
           "", "Values above 1 favor code points; values below 1 favor bytes. Decoding was excluded: these are comparisons of already prepared representations, not end-to-end text conversion costs.",
           "", "## Scaling and theoretical link", "",
           table(slopes[["language","representation","algorithm","empirical_log_log_slope","r_squared"]],["Language","Representation","Algorithm","Slope","R²"],{"Slope":lambda x:f"{x:.3f}","R²":lambda x:f"{x:.3f}"}),
           "", "With a fixed pattern, KMP is linear in input length. BMH has worst-case O(nm), which also scales linearly in n when m is fixed; its skips depend on the pattern and text. Aho–Corasick scans in approximately linear time for a fixed automaton plus output, subject to transition costs. The standard-library baseline is implementation-dependent. The slopes summarize a single nested-prefix series per language; they do not establish asymptotic bounds or statistical independence.",
           "", "## Ablation: BMH shift-table representation", "",
           table(abstats[["language","median_speedup_dense_over_hash","q1_speedup","q3_speedup","p_holm"]],["Language","Median speedup","Q1","Q3","Holm p"],{"Median speedup":lambda x:f"{x:.3f}×","Q1":lambda x:f"{x:.3f}","Q3":lambda x:f"{x:.3f}","Holm p":pf}),
           "", "The ablation changes only the byte-alphabet shift-table storage and lookup: unordered_map versus a fixed 256-entry array. It uses the same workloads, pattern sizes, match semantics and compiler flags. It does not imply the dense table is preferable for all Unicode alphabets or that BMH is universally fastest.",
           "", "## Memory", "",
           "The separate Windows memory runs report process peak working set and peak private commit in bytes. These include process startup, input storage, decoding preparation, and materialized outputs, not isolated algorithm auxiliary memory. See `tables/memory_summary.csv` and the memory scaling figure. Legacy heap instrumentation is excluded. See the measurement metadata for the run provenance.",
           "", "## Instance analysis (illustrative observed extremes, not typical effects)", ""]
    for _,r in examples.iterrows():
        # Title may contain vertical bar or non-Latin characters; retain it with source ID.
        lines.append(f"- {r.instance} ({r.title}), {r.language}/{r.representation}, {r.pattern_case}, {r.code_points:,} code points, {r.matches} matches: {r.faster} {r.fast_ms:.6f} ms vs {r.slower} {r.slow_ms:.6f} ms ({r.observed_speedup:.2f}×).")
    lines += ["","These cases motivate examining text length, byte representation, skip opportunities, match frequency and constant-factor costs. They were selected for illustration after observing the data and are not independent evidence of a general mechanism.",
              "", "## Limitations and interpretation", "",
              "- Wikipedia samples come from dated first shards and eligible article selection; they are not probability samples of all Arabic/English writing. Arabic and English articles are not translations or length-matched; language comparison is descriptive and may reflect content, alphabet, lengths, pattern frequencies and corpus selection.",
              "- The text cleaner approximates plain text; markup can remain. No canonical Unicode normalization or diacritic stripping was performed. Code points are not grapheme clusters.",
              "- Aho–Corasick was tested with one pattern. Its multi-pattern advantage cannot be evaluated from these results.",
              "- Hardware, compiler and flags are recorded but measurements represent one machine. No published same-instance timing replication is available in this bundle. The library baseline is the actual libstdc++ find, not a claim of universal state-of-the-art performance.",
              "- No parameters were tuned on test data; the BMH ablation is a controlled engineering variant, not part of the main ranking. The result is limited to UTF-8 bytes.",
              "- The source and reproducibility instructions accompany the evidence. Interpret newly measured results separately from the frozen paper results.",
              "", "## Figures and supporting files", "",
              "Five figures are in plots/; the full pairwise comparisons, pattern-level tables, empirical slopes, article-level data and memory summaries are in tables/.",
              ""]
    (out/"analysis_report.md").write_text("\n".join(lines),encoding="utf-8")
    (out/"requirements.txt").write_text(f"numpy=={np.__version__}\npandas=={pd.__version__}\nscipy=={scipy.__version__}\nmatplotlib=={matplotlib.__version__}\n")
    print("Rankings\n",rank.to_string(index=False))
    print("\nRepresentation\n",repr_stats.to_string(index=False))
    print("\nAblation\n",abstats.to_string(index=False))
    print("\nMain pairwise significant\n",comparisons.to_string(index=False))
    print("\nExamples\n",examples.to_string(index=False))
    print("Verified all exported data and generated 5 figures.")
if __name__=="__main__":main()
