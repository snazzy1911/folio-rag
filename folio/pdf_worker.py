"""Read a PDF from stdin in a short-lived, resource-limited process."""

import io
import sys

if sys.platform.startswith("linux"):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (6, 6))


def extract(raw):
    from pypdf import PdfReader

    pdf = PdfReader(io.BytesIO(raw))
    if pdf.is_encrypted or len(pdf.pages) > 100:
        raise ValueError
    pages = []
    length = 0
    for page in pdf.pages:
        text = page.extract_text()
        length += len(text)
        if length > 200_000:
            raise ValueError
        pages.append(text)
    return "\n".join(pages)


if __name__ == "__main__":
    try:
        sys.stdout.buffer.write(extract(sys.stdin.buffer.read()).encode())
    except Exception:
        sys.exit(1)
