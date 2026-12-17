# Dataset provenance and publication

The study used the first selected shards of the 2026-12-01 Arabic and English Wikipedia article dumps:

- Arabic: https://dumps.wikimedia.org/arwiki/20261201/arwiki-20261201-pages-articles1.xml-p1p340838.bz2
- English: https://dumps.wikimedia.org/enwiki/20261201/enwiki-20261201-pages-articles1.xml-p1p41242.bz2

The 250 prepared articles per language are identified in the two manifest CSV files inside `evidence/analysis_bundle.zip`. Each row contains the source article title, page ID, revision ID, final length, byte count and a permanent Wikipedia revision URL. The original dated dumps and full article texts are **not** committed. Short textual patterns in the workload manifest derive from Wikipedia text and are included solely to document the experiment. Attribution is to Wikipedia contributors; the sources and derivative text material are available under the applicable Wikipedia terms, including CC BY-SA 4.0 where applicable: https://creativecommons.org/licenses/by-sa/4.0/. See the revision links and https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use for details. The text cleaner removes selected markup and normalizes whitespace for experimental use, not linguistic normalization. No Quran dataset was used for the reported Wikipedia experiments.

The Arabic sample was produced with `scripts/prepare_wikipedia.py` and English with `scripts/prepare_datasets.py`; the original versions and measured data are archived. Exact dated dump availability depends on Wikimedia retention. If removed, reuse the original prepared datasets or obtain the identified revisions; do not silently substitute a different month's dump. The English corpus SHA-256 is preserved; the original Arabic corpus hash was not supplied. The fresh runner requires an identical revision manifest, lengths, concatenation and frozen workload match counts even for Arabic, but these do not establish bitwise identity of the Arabic corpus.
