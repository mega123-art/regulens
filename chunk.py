"""Step 3: cut every document into small searchable pieces, saved in chunks.jsonl."""
import json
import re
from pathlib import Path

import yaml
from langchain_text_splitters import RecursiveCharacterTextSplitter

SIZE = 1500  # characters, roughly 350 tokens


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
    """Yield (title, body). Headings that follow each other are joined into one title."""
    titles, body = [], []
    for line in text.splitlines():
        if re.match(r"#{1,6} ", line):
            if "".join(body).strip():
                yield " > ".join(titles), "\n".join(body).strip()
                titles, body = [], []
            titles.append(line.lstrip("# ").strip())
        else:
            body.append(line)
    if "".join(body).strip():
        yield " > ".join(titles), "\n".join(body).strip()


def split_table(table):
    """Cut a long table between rows, repeating the column titles in every piece."""
    head, rows = table[:2], table[2:]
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
    for part in re.split(r"((?:^\|.*\n?)+)", body, flags=re.M):
        if part.startswith("|"):
            yield from split_table(part.strip().splitlines())
        elif part.strip():
            yield from splitter.split_text(part.strip())


def suspicious_cells(text):
    """Table cells like '5,559,385 19': probably a footnote number stuck to a value."""
    cells = [c.strip() for line in text.splitlines() if line.startswith("|") for c in line.split("|")]
    return [c for c in cells if re.fullmatch(r"\d[\d,.]*%? \d{1,3}", c)]


def main():
    files = sorted(Path("parsed").glob("*.md")) + sorted(Path("data/demopay").glob("*.md"))
    chunks, warnings = [], []
    for path in files:
        text, facts = read(path)
        if not facts.get("allowed_roles"):
            raise SystemExit(f"ERROR: {path} does not say who may read it")
        found = [
            (title, piece) for title, body in sections(text) for piece in pieces(body)
        ]
        # A public file missing from TITLES stops the run with a KeyError.
        name = (f"DemoPay {facts['title']} (version {facts['version']})"
                if "title" in facts else TITLES[path.stem])
        for number, (section, piece) in enumerate(found, 1):
            chunks.append({
                "id": f"{path.stem}-{number:04d}",
                "source": path.stem,
                "section": section,
                "text": piece,
                "decimal_mark": DECIMAL_MARK.get(path.stem),
                **facts,
                "title": name,
            })
        warnings += [f"{path.stem}: '{cell}'" for cell in suspicious_cells(text)]
        print(f"{path.stem}: {len(found)} chunks")

    Path("chunks.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False, default=str) + "\n" for c in chunks)
    )
    print(f"\ntotal: {len(chunks)} chunks -> chunks.jsonl")
    print(f"\n{len(warnings)} suspicious table cells (compare these with the PDF):")
    print("\n".join(warnings))


if __name__ == "__main__":
    main()
