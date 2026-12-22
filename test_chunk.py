"""Quick checks for chunk.py. Run: uv run python test_chunk.py"""
from chunk import CHARTS, SIZE, pieces, sections, split, split_table, suspicious_cells, without_markers

table = ["| Country | Value |", "|---|---|"] + [f"| C{i} | {'9' * 100} |" for i in range(40)]
parts = list(split_table(table))
assert len(parts) > 1
assert all(p.startswith("| Country | Value |") for p in parts), "header lost"
assert all(len(p) <= SIZE for p in parts)
assert sum(p.count("| C") - 1 for p in parts) == 40, "rows lost"  # -1: "| Country"

assert list(sections("## Article 11\n\n## Contactless\n\ntext")) == [("Article 11 > Contactless", "text", True)]
# A sub-heading inside an article does not start a new parent.
assert [s[2] for s in sections("## Article 1\n\na\n\n## Amendments\n\nb")] == [True, False]
assert without_markers("<!-- page 2 -->\nx\n<!-- page 3 -->", 1) == ("x", 2, 2, 3)
table_with_caption = "Table 1: Fraud (2024)\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
assert list(pieces(table_with_caption))[-1].startswith("Table 1: Fraud (2024)\n| a | b |")
assert suspicious_cells("| BG | 5,559,385 19 | 65 |") == ["5,559,385 19"]
chart = "**Title:** Chart 14\n\n**Remote**\n\n| TRA | 26% |\n" + "x " * SIZE
assert list(split(f"{CHARTS} 30", chart)) == [chart], "chart description was cut"
print("all checks passed")
