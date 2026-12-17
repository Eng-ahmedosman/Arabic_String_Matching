import bz2
import xml.etree.ElementTree as ET
from pathlib import Path

INPUT = Path(
    "datasets/arabic/wikipedia/"
    "arwiki-20261201-pages-articles1.xml-p1p340838.bz2"
)

OUTPUT = Path("datasets/arabic/wikipedia/wikipedia_ar_wikitext.txt")


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    pages = 0
    characters = 0

    print("Starting Wikipedia extraction...")

    with bz2.open(INPUT, "rb") as source:
        context = ET.iterparse(source, events=("end",))

        for event, element in context:
            if element.tag.endswith("}page") or element.tag == "page":

                page_text = ""

                for child in element.iter():
                    if child.tag.endswith("}text") or child.tag == "text":
                        page_text = child.text or ""
                        break

                if page_text:
                    with OUTPUT.open(
                        "a",
                        encoding="utf-8",
                        newline="\n"
                    ) as output:
                        output.write(page_text)
                        output.write("\n")

                    characters += len(page_text)

                pages += 1

                element.clear()

                if pages % 1000 == 0:
                    print(
                        f"Processed: {pages} pages | "
                        f"Characters: {characters:,}"
                    )

    print("\nExtraction completed!")
    print(f"Pages processed: {pages:,}")
    print(f"Characters extracted: {characters:,}")
    print(f"Output: {OUTPUT}")


if __name__ == "__main__":
    main()