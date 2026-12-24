import os
import subprocess
import sys
from pathlib import Path

from .retrieval import tokens
from .storage import CollectionError


def extract(name, data):
    if not name or len(name) > 180 or not name.isprintable() or "/" in name or "\\" in name:
        raise CollectionError("Use a simple file name up to 180 characters.")
    if len(data) > 2_000_000:
        raise CollectionError("File exceeds 2 MB.")
    try:
        if name.lower().endswith(".pdf"):
            worker = Path(__file__).with_name("pdf_worker.py")
            data = subprocess.run(
                [sys.executable, "-I", str(worker)],
                input=data,
                env={k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ},
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=True,
            ).stdout
        elif not name.lower().endswith((".txt", ".md")):
            raise CollectionError("Choose a PDF, TXT or Markdown file.")
        body = data.decode("utf-8-sig").strip()
    except (UnicodeError, subprocess.SubprocessError) as exc:
        raise CollectionError("Use UTF-8 text or an unlocked text PDF of up to 100 pages.") from exc
    if len(body) > 200_000 or "\x00" in body or not tokens(body):
        raise CollectionError("Use searchable text with at most 200,000 characters.")
    return body
