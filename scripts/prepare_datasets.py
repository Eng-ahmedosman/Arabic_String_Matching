#!/usr/bin/env python3
"""Prepare reproducible Arabic/English Wikipedia samples in a single run.

Run from the Arabic_String_Matching project root using the existing .venv.
The Arabic source is the already downloaded dated dump. English is streamed
from the equivalent dated Wikimedia snapshot; only the needed prefix is read.
"""
from __future__ import annotations

import argparse
import bz2
import csv
import gzip
import hashlib
import html
import json
import re
import shutil
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import BinaryIO, Callable

DATE = "20261201"
USER_AGENT = "ArabicStringMatchingCourseProject/1.0 (educational text benchmark)"
MIN_CHARS = 2000
LIMIT = 250


def clean_text(raw: str) -> str:
    import mwparserfromhell

    code = mwparserfromhell.parse(raw)
    for tag in code.filter_tags():
        if str(tag.tag).strip().lower() in {"ref", "references", "gallery", "table", "math"}:
            try:
                code.remove(tag)
            except ValueError:
                pass

    ignored = {"file", "image", "category", "ملف", "صورة", "تصنيف"}
    for link in code.filter_wikilinks():
        title = str(link.title).strip()
        if ":" in title and title.split(":", 1)[0].lower() in ignored:
            try:
                code.remove(link)
            except ValueError:
                pass

    return re.sub(r"\s+", " ", code.strip_code()).strip()


def request(url: str):
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": USER_AGENT}),
        timeout=90,
    )


def first_shard(language: str, date: str) -> str:
    wiki = language + "wiki"
    base = f"https://dumps.wikimedia.org/{wiki}/{date}/"
    pattern = re.compile(
        rf"{wiki}-{date}-pages-articles\d*\.xml-p(\d+)p(\d+)\.bz2"
    )
    with request(base) as response:
        page = html.unescape(response.read().decode("utf-8"))
    matches = {m.group(0): int(m.group(1)) for m in pattern.finditer(page)}
    if not matches:
        raise RuntimeError(f"No split article dump found at {base}")
    filename = min(matches, key=lambda name: (matches[name], name))
    return base + filename


def prepare(
    source: BinaryIO,
    output: Path,
    language: str,
    source_url: str,
    date: str,
    limit: int,
    cleaner: Callable[[str], str] = clean_text,
) -> dict:
    """Read page-sized XML elements; preserve raw selected records and provenance."""
    output.mkdir(parents=True, exist_ok=True)
    articles = output / "articles"
    articles.mkdir()
    count = total_chars = total_bytes = 0
    corpus_hash = hashlib.sha256()

    with (output / "corpus.txt").open("wb") as corpus, \
            (output / "manifest.csv").open("w", encoding="utf-8", newline="") as manifest, \
            gzip.open(output / "raw_articles.jsonl.gz", "wt", encoding="utf-8", newline="\n") as raw_output:
        writer = csv.writer(manifest)
        writer.writerow(["filename", "title", "page_id", "revision_id",
                         "code_points", "bytes", "source"])
        events = ET.iterparse(source, events=("start", "end"))
        _, root = next(events)
        ns = root.tag.split("}", 1)[0] + "}" if root.tag.startswith("{") else ""
        for event, page in events:
            if event != "end" or page.tag != ns + "page":
                continue

            if page.findtext(ns + "ns") == "0" and page.find(ns + "redirect") is None:
                title = page.findtext(ns + "title", "")
                page_id = page.findtext(ns + "id", "")
                rev = page.find(ns + "revision")
                if rev is not None:
                    revision_id = rev.findtext(ns + "id", "")
                    raw = rev.findtext(".//" + ns + "text", "")
                    if raw:
                        text = cleaner(raw)
                        if len(text) >= MIN_CHARS:
                            count += 1
                            filename = f"article_{count:04d}.txt"
                            data = text.encode("utf-8")
                            (articles / filename).write_bytes(data)
                            chunk = data + b"\n\n"
                            corpus.write(chunk)
                            corpus_hash.update(chunk)
                            total_chars += len(text)
                            total_bytes += len(data)
                            revision_url = f"https://{language}.wikipedia.org/w/index.php?oldid={revision_id}"
                            writer.writerow([filename, title, page_id, revision_id,
                                             len(text), len(data), revision_url])
                            raw_output.write(json.dumps(
                                {"filename": filename, "title": title, "page_id": page_id,
                                 "revision_id": revision_id, "url": revision_url, "wikitext": raw},
                                ensure_ascii=False,
                            ) + "\n")
                            if count % 25 == 0 or count == limit:
                                print(f"[{language}] {count}/{limit} articles | "
                                      f"{total_chars:,} code points", flush=True)
            root.clear()
            if count >= limit:
                break

    if count != limit:
        raise RuntimeError(f"Only {count} eligible articles found (requested {limit})")

    summary = {
        "language": language,
        "dump_date": date,
        "dump_url": source_url,
        "articles": count,
        "minimum_code_points_per_article": MIN_CHARS,
        "article_code_points": total_chars,
        "article_bytes": total_bytes,
        "corpus_code_points": total_chars + 2 * count,
        "corpus_bytes": total_bytes + 2 * count,
        "corpus_sha256": corpus_hash.hexdigest(),
        "selection": "first eligible nonredirect main-namespace articles from the first selected dump shard",
        "preprocessing": "mwparserfromhell 0.7.3; selected markup/links removed; strip_code; whitespace collapsed",
        "note": "Convenience sample, not random or a complete corpus; plain text approximation.",
    }
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    (output / "SOURCE.txt").write_text(
        f"Wikipedia ({language}) contributors\n"
        f"Dump: {source_url}\n"
        "Article attribution and revision links: manifest.csv\n"
        "Original selected wikitext: raw_articles.jsonl.gz\n"
        "Derived corpus: markup and whitespace modified for benchmarking.\n"
        "Reuse: https://www.wikipedia.org/ and https://creativecommons.org/licenses/by-sa/4.0/\n"
        "The corpus is not a verified religious-content-free collection.\n",
        encoding="utf-8",
    )
    return summary


def run_one(root: Path, language: str, date: str, limit: int) -> dict:
    parent = root / "datasets" / {"ar": "arabic", "en": "english"}[language] / "wikipedia"
    parent.mkdir(parents=True, exist_ok=True)
    output = parent / "prepared"
    if output.exists():
        summary_file = output / "summary.json"
        if summary_file.is_file():
            summary = json.loads(summary_file.read_text(encoding="utf-8"))
            if (summary.get("articles") == limit and summary.get("dump_date") == date
                    and summary.get("language") == language
                    and (output / "corpus.txt").is_file()
                    and (output / "manifest.csv").is_file()
                    and (output / "raw_articles.jsonl.gz").is_file()
                    and len(list((output / "articles").glob("*.txt"))) == limit):
                print(f"[{language}] Already prepared; skipping.", flush=True)
                return summary
        raise RuntimeError(f"Existing output is not a matching completed sample: {output}. "
                           "No files overwritten; use a different output or move this folder first.")

    wiki = language + "wiki"
    local_pattern = re.compile(rf"{wiki}-{date}-pages-articles\d*\.xml-p(\d+)p(\d+)\.bz2")
    files = [(int(match.group(1)), file)
             for file in parent.glob("*.bz2")
             if (match := local_pattern.fullmatch(file.name))]
    local = min(files, key=lambda pair: pair[0])[1] if files else None

    with tempfile.TemporaryDirectory(prefix=".prepare-", dir=parent) as temp:
        staging = Path(temp) / "sample"

        if local:
            source_url = f"https://dumps.wikimedia.org/{wiki}/{date}/{local.name}"
            print(f"[{language}] Reading local archive: {local.name}", flush=True)
            with bz2.open(local, "rb") as source:
                summary = prepare(source, staging, language, source_url, date, limit)
        elif language == "ar":
            raise FileNotFoundError(f"No dated Arabic article archive found in {parent}")
        else:
            print("[en] Locating matching dated English dump...", flush=True)
            source_url = first_shard(language, date)
            print(f"[en] Streaming: {source_url}\n"
                  "[en] Only the prefix required for the sample will be read.", flush=True)
            with request(source_url) as remote:
                with bz2.BZ2File(remote, "rb") as source:
                    summary = prepare(source, staging, language, source_url, date, limit)

        staging.rename(output)
    print(f"[{language}] COMPLETE: {output}", flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--date", default=DATE)
    parser.add_argument("--limit", type=int, default=LIMIT)
    parser.add_argument("--arabic-only", action="store_true")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")

    root = args.root.resolve()
    if not (root / "CMakeLists.txt").is_file():
        parser.error("Run from the project root (CMakeLists.txt must exist).")

    import mwparserfromhell
    if mwparserfromhell.__version__ != "0.7.3":
        raise RuntimeError("Expected mwparserfromhell 0.7.3. Activate the existing .venv.")

    scripts = root / "scripts"
    scripts.mkdir(exist_ok=True)
    target = scripts / "prepare_datasets.py"
    this_file = Path(__file__).resolve()
    if this_file != target.resolve() and not target.exists():
        shutil.copy2(this_file, target)
    elif this_file != target.resolve() and target.read_bytes() != this_file.read_bytes():
        print("[warning] Existing project script was not overwritten; keep this downloaded version.", flush=True)

    results = [run_one(root, "ar", args.date, args.limit)]
    if not args.arabic_only:
        results.append(run_one(root, "en", args.date, args.limit))
    print("\nDATASETS READY")
    for result in results:
        print(f"{result['language']}: {result['articles']} articles | "
              f"{result['corpus_bytes']:,} bytes | {result['corpus_code_points']:,} code points")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(f"ERROR: {error}") from error
