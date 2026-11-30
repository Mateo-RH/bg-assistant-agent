"""Convert a board game PDF manual to Markdown and upload it to S3.

No LLMs involved: text is extracted locally with PyMuPDF (pymupdf4llm). By default
it uses PyMuPDF's local layout analysis to detect headings, lists and tables, and
drops running page headers/footers. --no-layout falls back to font-size heuristics.

Writes to the bucket:
    manuals/<slug>.md      extracted Markdown, with <!-- page N --> markers
    manuals/<slug>.pdf     original PDF, so manuals can be re-extracted later
    manuals/index.json     one entry per manual, keyed by slug:
        {"<slug>": {"game": "Root", "pages": 24, "chars": 81234,
                    "source": "rules.pdf", "uploaded_at": "2026-01-31T12:00:00+00:00"}}

The agent (app/agent.py) reads index.json and the .md files. It looks manuals
up by slug or by slugified `game`, and uses `uploaded_at` to invalidate its
cache, so re-uploading a manual is picked up within a few minutes.

Usage:
    uv run scripts/upload_manual.py rules.pdf --game "Root" \\
        --bucket my-manuals-bucket --profile my-profile

    # Preview the Markdown locally without uploading:
    uv run scripts/upload_manual.py rules.pdf --game "Root" --out-dir ./out
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pymupdf
import pymupdf4llm

# Keep in sync with MANUALS_PREFIX in app/agent.py and the IAM policy in terraform/main.tf.
PREFIX = "manuals/"
INDEX_KEY = f"{PREFIX}index.json"
# Pages with less extracted text than this are probably scanned images (no OCR here).
MIN_PAGE_CHARS = 50


def slugify(text: str) -> str:
    # Must match _slugify() in app/agent.py, which uses it to look manuals up by name.
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def clean(text: str) -> str:
    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)  # trailing whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)  # runs of blank lines
    return text.strip()


def pdf_to_markdown(pdf_path: Path, game: str, layout: bool) -> tuple[str, int]:
    """Return (markdown, page_count): YAML front matter, then each page after a <!-- page N --> marker."""
    pymupdf4llm.use_layout(layout)
    options = {"header": False, "footer": False, "use_ocr": False} if layout else {}
    with pymupdf.open(pdf_path) as doc:
        chunks = pymupdf4llm.to_markdown(doc, page_chunks=True, show_progress=False, **options)

    pages = []
    for number, chunk in enumerate(chunks, start=1):
        text = clean(chunk["text"])
        if len(text) < MIN_PAGE_CHARS:
            print(f"warning: page {number} has almost no text (image-only?)", file=sys.stderr)
        pages.append(f"<!-- page {number} -->\n\n{text}")

    # JSON-encoded strings are valid YAML scalars, so odd characters can't break the front matter.
    front_matter = {"game": game, "source": pdf_path.name, "pages": len(chunks)}
    header = "---\n" + "".join(f"{k}: {json.dumps(v)}\n" for k, v in front_matter.items() if v is not None) + "---"
    return header + "\n\n" + "\n\n".join(pages) + "\n", len(chunks)


def upload(s3, bucket: str, slug: str, pdf_path: Path, markdown: str, entry: dict) -> None:
    s3.put_object(
        Bucket=bucket,
        Key=f"{PREFIX}{slug}.md",
        Body=markdown.encode(),
        ContentType="text/markdown; charset=utf-8",
    )
    s3.upload_file(str(pdf_path), bucket, f"{PREFIX}{slug}.pdf", ExtraArgs={"ContentType": "application/pdf"})

    # Read-modify-write: fine for a manual CLI, not safe for concurrent uploads.
    try:
        index = json.loads(s3.get_object(Bucket=bucket, Key=INDEX_KEY)["Body"].read())
    except s3.exceptions.NoSuchKey:
        index = {}
    index[slug] = entry
    s3.put_object(
        Bucket=bucket,
        Key=INDEX_KEY,
        Body=json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False).encode(),
        ContentType="application/json",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path, help="path to the PDF manual")
    parser.add_argument("--game", required=True, help='game name, e.g. "Root"')
    parser.add_argument("--slug", help="S3 file name (default: derived from the game name)")
    parser.add_argument("--bucket", default=os.getenv("MANUALS_BUCKET"), help="S3 bucket (default: $MANUALS_BUCKET)")
    parser.add_argument("--profile", default=os.getenv("AWS_PROFILE"), help="AWS profile (default: $AWS_PROFILE)")
    parser.add_argument("--out-dir", type=Path, help="write the Markdown here instead of uploading")
    parser.add_argument("--no-layout", action="store_true", help="use font-size heuristics instead of layout analysis")
    args = parser.parse_args()

    if not args.pdf.is_file():
        parser.error(f"not a file: {args.pdf}")
    if not args.out_dir and not args.bucket:
        parser.error("--bucket (or $MANUALS_BUCKET) is required unless --out-dir is given")

    slug = args.slug or slugify(args.game)
    print(f"Extracting {args.pdf} ...")
    markdown, page_count = pdf_to_markdown(args.pdf, args.game, layout=not args.no_layout)

    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out = args.out_dir / f"{slug}.md"
        out.write_text(markdown)
        print(f"Wrote {out} ({page_count} pages, {len(markdown):,} chars)")
        return

    import boto3

    s3 = boto3.Session(profile_name=args.profile or None).client("s3")
    entry = {
        "game": args.game,
        "pages": page_count,
        "chars": len(markdown),
        "source": args.pdf.name,
        "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    upload(s3, args.bucket, slug, args.pdf, markdown, entry)
    print(f"Uploaded s3://{args.bucket}/{PREFIX}{slug}.md ({page_count} pages, {len(markdown):,} chars)")


if __name__ == "__main__":
    main()
