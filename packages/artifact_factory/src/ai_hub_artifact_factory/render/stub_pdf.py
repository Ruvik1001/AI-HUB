"""Minimal valid PDF for CI when LibreOffice is absent (explicitly marked stub)."""

from __future__ import annotations


def minimal_pdf(*, pages: int = 1, title: str = "stub") -> bytes:
    """Build a tiny multi-page PDF with unique content streams per page."""
    pages = max(1, min(int(pages), 40))
    objects: list[bytes] = []
    # 1: catalog, 2: pages, 3..: page objects + contents

    def obj(n: int, body: bytes) -> bytes:
        return f"{n} 0 obj\n".encode() + body + b"\nendobj\n"

    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(pages))
    objects.append(obj(1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objects.append(
        obj(2, f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    )
    for i in range(pages):
        page_id = 3 + i * 2
        content_id = page_id + 1
        stream = f"BT /F1 12 Tf 50 700 Td (Page {i + 1} {title[:40]}) Tj ET".encode()
        objects.append(
            obj(
                page_id,
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Contents {content_id} 0 R /Resources << /Font << /F1 << "
                    f"/Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
                ).encode(),
            )
        )
        objects.append(
            obj(content_id, f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
        )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for o in objects:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(out)
