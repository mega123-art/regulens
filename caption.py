"""Describe the charts in a PDF with a model that can see images. Saved in captions/.

Run: uv run --env-file .env python caption.py fraud_report_2025 [page numbers]
"""
import base64
import io
import json
import os
import sys
from pathlib import Path

import pypdfium2
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

MODEL = "anthropic/claude-sonnet-5.6"  # read page 11 correctly where Haiku slipped

PROMPT = """This is one page of a report. Describe each chart on it, so that someone searching for its contents can find it.
For each chart give: its title exactly as printed, what is compared, the unit and the years, and the values that are printed on it.
Make sure each value is matched to the right category and year, using the legend and the order of the bars.
Never estimate a value from the height of a bar or line. If you are not sure which bar a number belongs to, say so.
Ignore the body text of the page. If the page has no chart, reply with exactly NONE."""


def chart_pages(name):
    """Pages holding an image big enough to be a chart (small ones are decoration)."""
    pictures = json.loads(Path(f"parsed/{name}.json").read_text())["pictures"]
    pages = set()
    for picture in pictures:
        box = picture["prov"][0]["bbox"]
        if abs(box["r"] - box["l"]) > 150 and abs(box["t"] - box["b"]) > 80:
            pages.add(picture["prov"][0]["page_no"])
    return sorted(pages)


def page_png(pdf, number):
    buffer = io.BytesIO()
    pdf[number - 1].render(scale=2).to_pil().save(buffer, format="PNG")
    return buffer.getvalue()


def main():
    name = sys.argv[1]
    pages = [int(a) for a in sys.argv[2:]] or chart_pages(name)
    out = Path("captions") / f"{name}.json"
    out.parent.mkdir(exist_ok=True)
    done = json.loads(out.read_text()) if out.exists() else {}
    model = ChatOpenAI(
        model=MODEL, base_url="https://openrouter.ai/api/v1",
        api_key=os.environ["OPEN_ROUTER_KEY"], max_tokens=12000,
    )
    pdf = pypdfium2.PdfDocument(f"data/{name}.pdf")
    tokens_in = tokens_out = 0
    for number in pages:
        if str(number) in done:  # already paid for
            continue
        image = base64.b64encode(page_png(pdf, number)).decode()
        reply = model.invoke([HumanMessage(content=[
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}},
        ])])
        if reply.response_metadata.get("finish_reason") == "length":
            sys.exit(f"ERROR: the description of page {number} was cut off")
        done[str(number)] = reply.content.strip()
        out.write_text(json.dumps(done, indent=1, ensure_ascii=False))
        tokens_in += reply.usage_metadata["input_tokens"]
        tokens_out += reply.usage_metadata["output_tokens"]
        print(f"page {number}: described", flush=True)
    print(f"{tokens_in:,} tokens in, {tokens_out:,} out")


if __name__ == "__main__":
    main()
