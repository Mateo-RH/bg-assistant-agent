"""Agent tools over the board game manuals that scripts/upload_manual.py puts in S3.

Bucket layout:
    manuals/index.json     {slug: {game, pages, uploaded_at, ...}}
    manuals/<slug>.md      one rulebook as Markdown, with <!-- page N --> markers
"""

import json
import os
import re
import time
from functools import cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from langchain_core.tools import tool

PREFIX = "manuals/"
# How long a warm Lambda trusts its cached index before re-reading it from S3,
# so newly uploaded manuals show up without a redeploy.
INDEX_TTL_SECONDS = 300

UNAVAILABLE = "The manuals library is unavailable right now. Use web search instead."

_index: dict[str, dict] = {}
_index_loaded_at = 0.0
# slug -> (uploaded_at, markdown); re-uploading a manual changes uploaded_at and invalidates it.
_manuals: dict[str, tuple[str, str]] = {}


def _bucket() -> str | None:
    # Read lazily: app.agent loads .env after its imports.
    return os.getenv("MANUALS_BUCKET") or None


@cache
def _s3():
    return boto3.client("s3")


def _read(key: str) -> str:
    return _s3().get_object(Bucket=_bucket(), Key=key)["Body"].read().decode()


def _load_index() -> dict[str, dict]:
    global _index, _index_loaded_at
    if time.monotonic() - _index_loaded_at > INDEX_TTL_SECONDS:
        try:
            _index = json.loads(_read(f"{PREFIX}index.json"))
        except ClientError as e:
            if e.response["Error"]["Code"] != "NoSuchKey":
                raise
            _index = {}  # bucket exists but nothing uploaded yet
        _index_loaded_at = time.monotonic()
    return _index


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _describe(slug: str, entry: dict) -> str:
    suffix = f" ({entry['pages']} pages)" if entry.get("pages") else ""
    return f"- {slug}: {entry['game']}{suffix}"


def _catalog(index: dict[str, dict]) -> str:
    return "\n".join(_describe(slug, entry) for slug, entry in sorted(index.items()))


@tool
def list_manuals() -> str:
    """List the board games whose official rulebooks are in the manuals library.

    Returns one line per manual: its manual id and game name. Check this
    before answering a rules question, and pass the manual id to get_manual.
    """
    if not _bucket():
        return "No manuals are available. Use web search instead."
    try:
        index = _load_index()
    except (BotoCoreError, ClientError):
        return UNAVAILABLE
    if not index:
        return "No manuals are available. Use web search instead."
    return _catalog(index)


@tool
def get_manual(game: str) -> str:
    """Load the full rulebook for one game from the manuals library, as Markdown.

    Args:
        game: The manual id from list_manuals (e.g. "root"). A game name
            also works when only one manual for that game is in the library.

    Page breaks are marked with <!-- page N --> comments; use them to cite pages.
    """
    if not _bucket():
        return "No manuals are available. Use web search instead."
    try:
        index = _load_index()
    except (BotoCoreError, ClientError):
        return UNAVAILABLE

    wanted = _slugify(game)
    if wanted in index:
        slug = wanted
    else:
        matches = [s for s, entry in index.items() if _slugify(entry["game"]) == wanted]
        if len(matches) > 1:
            options = _catalog({s: index[s] for s in matches})
            return f"There are several manuals for '{game}'. Call get_manual again with one of these ids:\n{options}"
        if not matches:
            available = _catalog(index) or "(none)"
            return f"No manual for '{game}' in the library. Use web search instead.\nAvailable manuals:\n{available}"
        slug = matches[0]

    uploaded_at = index[slug].get("uploaded_at", "")
    cached = _manuals.get(slug)
    if cached and cached[0] == uploaded_at:
        return cached[1]
    try:
        markdown = _read(f"{PREFIX}{slug}.md")
    except (BotoCoreError, ClientError):
        return UNAVAILABLE
    _manuals[slug] = (uploaded_at, markdown)
    return markdown
