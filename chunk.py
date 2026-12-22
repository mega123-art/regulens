"""Step 3: cut every document into small pieces for search (chunks.jsonl),
grouped into larger sections for the model to read (saved in PostgreSQL)."""
import json
import re
from pathlib import Path

import yaml
from langchain_text_splitters import RecursiveCharacterTextSplitter

import db

SIZE = 1500  # characters in a chunk, roughly 350 tokens
PARENT_SIZE = 6000  # most characters in a parent section
CHARTS = "Charts on page"  # section title of the chart descriptions
PAGE = re.compile(r"<!-- page (\d+) -->")  # written by parse.py


PUBLIC = {"classification": "PUBLIC", "allowed_roles": ["employee", "compliance", "executive"]}


# The name of each public document. It is searched along with the text, because a
# chunk rarely says which law it belongs to. DemoPay files carry their own titles.
TITLES = {
    "psd2": "Directive (EU) 2015/2366 on payment services (PSD2)",
    "rts_sca_2018": "Delegated Regulation (EU) 2018/389 on strong customer authentication",
    "rts_amendment_2022": "Delegated Regulation (EU) 2022/2360, amending Regulation (EU) 2018/389",
    "psr_proposal_2023": "Proposal for a Payment Services Regulation, COM(2023) 367 (draft, not law)",
    "psr_proposal_2023_annex": "Annexes to the proposed Payment Services Regulation, COM(2023) 367 (draft, not law)",
    "dora_2022": "Regulation (EU) 2022/2554 on digital operational resilience (DORA)",
    "fraud_report_2025": "EBA-ECB Report on Payment Fraud, 2025",
}

DECIMAL_MARK = {"rts_sca_2018": ",", "fraud_report_2025": "."}

# No overlap: Voyage's contextual model already reads neighbouring chunks together.
splitter = RecursiveCharacterTextSplitter(chunk_size=SIZE, chunk_overlap=0)


def read(path):
    """Return (text, facts). DemoPay files carry their facts in a block at the top."""
    text = path.read_text()
    if text.startswith("---"):
        _, header, body = text.split("---", 2)
        return body, yaml.safe_load(header)
    # Only files from parsed/ (public PDFs) get public access by default.
    return text, PUBLIC if path.parent.name == "parsed" else {}


def sections(text):
    """Yield (title, body, starts_parent). Headings that follow each other are joined.

    In a law a new parent starts at "Article N", so the sub-headings stay with their article.
    Other documents start one at each "#" or "##" heading.
    """
    has_articles = re.search(r"^## Article \d+", text, re.M)
    titles, body, starts = [], [], False
    for line in text.splitlines():
        heading = re.match(r"(#{1,6}) (.*)", line)
        if not heading:
            body.append(line)
            continue
        if PAGE.sub("", "".join(body)).strip():
            yield " > ".join(titles), "\n".join(body).strip(), starts
            titles, body, starts = [], [], False
        marks, name = heading.groups()
        titles.append(name.strip())
        starts |= bool(re.match(r"Article \d+", name)) if has_articles else len(marks) <= 2
    if PAGE.sub("", "".join(body)).strip():
        yield " > ".join(titles), "\n".join(body).strip(), starts


def split_table(table, caption=""):
    """Cut a long table between rows, repeating its caption and column titles."""
    head, rows = table[:2], table[2:]
    if caption:
        head = [caption] + head
    piece = []
    for row in rows:
        if piece and len("\n".join(head + piece + [row])) > SIZE:
            yield "\n".join(head + piece)
            piece = []
        piece.append(row)
    yield "\n".join(head + piece)


def pieces(body):
    """Split a section, treating tables and ordinary text differently."""
    # Put squashed list points "(a)", "(b)" on their own lines.
    body = re.sub(r"(?<=[:;]) (?=\([a-z]\) )", "\n", body)
    caption = ""
    for part in re.split(r"((?:^\|.*\n?)+)", body, flags=re.M):
        if part.startswith("|"):
            yield from split_table(part.strip().splitlines(), caption)
        elif part.strip():
            lines = [l for l in part.splitlines() if l.strip() and not l.startswith("<!--")]
            if lines:  # a "Table 1: ..." line belongs to the table that follows it
                caption = lines[-1] if lines[-1].startswith("Table ") else ""
            yield from splitter.split_text(part.strip())


def split(section, body):
    """A chart description stays whole: cut up, its tables lose the chart title and labels."""
    return [body] if section.startswith(CHARTS) else pieces(body)


def without_markers(piece, page):
    """Remove page markers. Return (text, first page, last page, page we are now on)."""
    first = last = None
    for i, part in enumerate(PAGE.split(piece)):
        if i % 2:
            page = int(part)
        elif part.strip():
            first, last = first or page, page
    return re.sub(r"\n{3,}", "\n\n", PAGE.sub("", piece)).strip(), first, last, page


def suspicious_cells(text):
    """Table cells like '5,559,385 19': probably a footnote number stuck to a value."""
    cells = [c.strip() for line in text.splitlines() if line.startswith("|") for c in line.split("|")]
    return [c for c in cells if re.fullmatch(r"\d[\d,.]*%? \d{1,3}", c)]


def chart_sections(name):
    """Chart descriptions written by caption.py, one section per page."""
    path = Path("captions") / f"{name}.json"
    if not path.exists():
        return []
    return [
        # The title warns both the model and the reader that a machine read these values.
        (f"{CHARTS} {page}, read from the image by AI", f"<!-- page {page} -->\n{text}", True)
        for page, text in json.loads(path.read_text()).items()
        if text != "NONE"
    ]


def main():
    files = sorted(Path("parsed").glob("*.md")) + sorted(Path("data/demopay").glob("*.md"))
    chunks, parents, documents, warnings = [], {}, [], []
    for path in files:
        text, facts = read(path)
        if not facts.get("allowed_roles"):
            raise SystemExit(f"ERROR: {path} does not say who may read it")
        # A public file missing from TITLES stops the run with a KeyError.
        name = (f"DemoPay {facts['title']} (version {facts['version']})"
                if "title" in facts else TITLES[path.stem])
        shared = {"source": path.stem, "decimal_mark": DECIMAL_MARK.get(path.stem),
                  **facts, "title": name}
        # The file the text came from: the PDF for parsed/ files, else the file itself.
        original = Path("data") / f"{path.stem}.pdf" if path.parent.name == "parsed" else path
        documents.append({"source": path.stem, "title": name, "path": original,
                          "status": facts.get("status")})
        page, parent, new_parent, number, groups = None, None, True, 0, 0
        for section, body, starts in [*sections(text), *chart_sections(path.stem)]:
            new_parent = new_parent or starts
            for piece in split(section, body):
                piece, first, last, page = without_markers(piece, page)
                if not piece:
                    continue
                if new_parent or len(parent["text"]) + len(piece) > PARENT_SIZE:
                    groups += 1
                    parent = {"id": f"{path.stem}-p{groups:03d}", "section": section,
                              "text": "", "pages": None, **shared}
                    parents[parent["id"]] = parent
                    new_parent, last_section = False, section
                if section != last_section:
                    parent["text"] += f"\n\n[{section}]"
                    last_section = section
                parent["text"] = f"{parent['text']}\n\n{piece}".strip()
                if first:
                    parent["pages"] = [(parent["pages"] or [first])[0], last]
                number += 1
                chunks.append({
                    "id": f"{path.stem}-{number:04d}",
                    "parent_id": parent["id"],
                    "section": section,
                    "text": piece,
                    "pages": [first, last] if first else None,
                    **shared,
                })
        warnings += [f"{path.stem}: '{cell}'" for cell in suspicious_cells(text)]
        print(f"{path.stem}: {number} chunks in {groups} parent sections")

    # The database first: if it is not running, chunks.jsonl is left as it was.
    new, changed, removed = db.save(documents, parents.values())
    Path("chunks.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False, default=str) + "\n" for c in chunks)
    )
    print(f"\ntotal: {len(chunks)} chunks in {len(parents)} parent sections")
    for label, names in (("new", new), ("changed", changed), ("removed", removed)):
        if names:
            print(f"{label} since last run: {', '.join(names)}")
    if not (new or changed or removed):
        print("no document file has changed since last run")
    print(f"\n{len(warnings)} suspicious table cells (compare these with the PDF):")
    print("\n".join(warnings))


if __name__ == "__main__":
    main()
