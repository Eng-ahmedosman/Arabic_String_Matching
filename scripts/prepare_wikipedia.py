import argparse
import bz2
import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import mwparserfromhell


def clean_text(raw):
    code = mwparserfromhell.parse(raw)

    for tag in code.filter_tags():
        name = str(tag.tag).strip().lower()

        if name in {"ref", "references", "gallery", "table", "math"}:
            try:
                code.remove(tag)
            except ValueError:
                pass

    ignored_links = {
        "file", "image", "category",
        "ملف", "صورة", "تصنيف"
    }

    for link in code.filter_wikilinks():
        title = str(link.title).strip()
        prefix = title.split(":", 1)[0].lower()

        if ":" in title and prefix in ignored_links:
            try:
                code.remove(link)
            except ValueError:
                pass

    text = code.strip_code()
    return re.sub(r"\s+", " ", text).strip()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", required=True)
    parser.add_argument("--limit", type=int, default=250)

    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=False)

    articles = args.output / "articles"
    articles.mkdir()

    count = 0
    total_chars = 0

    with bz2.open(args.input, "rb") as source, \
         (args.output / "corpus.txt").open(
             "w", encoding="utf-8", newline="\n"
         ) as corpus, \
         (args.output / "manifest.csv").open(
             "w", encoding="utf-8", newline=""
         ) as metadata:

        writer = csv.writer(metadata)

        writer.writerow([
            "filename", "title", "page_id",
            "revision_id", "code_points", "bytes", "source"
        ])

        context = ET.iterparse(source, events=("start", "end"))
        _, root = next(context)

        ns = root.tag.split("}")[0] + "}" if "}" in root.tag else ""

        for event, page in context:

            if event != "end" or page.tag != ns + "page":
                continue

            namespace = page.findtext(ns + "ns")

            redirect = page.find(ns + "redirect")

            if namespace == "0" and redirect is None:

                title = page.findtext(ns + "title", "")
                page_id = page.findtext(ns + "id", "")
                revision = page.find(ns + "revision")

                if revision is not None:

                    revision_id = revision.findtext(ns + "id", "")
                    raw = revision.findtext(".//" + ns + "text", "")

                    cleaned = clean_text(raw)

                    if len(cleaned) >= 2000:

                        count += 1
                        total_chars += len(cleaned)

                        filename = f"article_{count:04d}.txt"
                        data = cleaned.encode("utf-8")

                        (articles / filename).write_bytes(data)

                        corpus.write(cleaned + "\n\n")

                        url = (
                            f"https://{args.lang}.wikipedia.org/"
                            f"w/index.php?oldid={revision_id}"
                        )

                        writer.writerow([
                            filename,
                            title,
                            page_id,
                            revision_id,
                            len(cleaned),
                            len(data),
                            url
                        ])

                        if count % 25 == 0:
                            print(
                                f"Articles: {count} | "
                                f"Code points: {total_chars:,}",
                                flush=True
                            )

            root.clear()

            if count >= args.limit:
                break

    print("\nPreparation completed!")
    print(f"Articles extracted: {count}")
    print(f"Total code points: {total_chars:,}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()