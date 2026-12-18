"""PDF page rasterization — optional backends; fake backend for CI."""

from __future__ import annotations

import struct
import zlib
from typing import Protocol


class RasterBackend(Protocol):
    def rasterize(self, pdf_bytes: bytes, *, max_pages: int = 40) -> list[bytes]:
        """Return PNG (or other image) bytes per page."""


class FakeRasterBackend:
    """Deterministic tiny PNG per PDF page count estimate (CI / no poppler)."""

    def rasterize(self, pdf_bytes: bytes, *, max_pages: int = 40) -> list[bytes]:
        pages = _estimate_pdf_pages(pdf_bytes)
        pages = max(1, min(pages, max_pages))
        return [_minimal_png(40 + i, 30 + (i % 5), seed=i) for i in range(pages)]


class PdfiumRasterBackend:
    """Optional pypdfium2 backend when installed."""

    def rasterize(self, pdf_bytes: bytes, *, max_pages: int = 40) -> list[bytes]:
        import pypdfium2 as pdfium  # type: ignore

        pdf = pdfium.PdfDocument(pdf_bytes)
        out: list[bytes] = []
        n = min(len(pdf), max_pages)
        for i in range(n):
            page = pdf[i]
            bitmap = page.render(scale=1.5)
            pil = bitmap.to_pil()
            import io

            buf = io.BytesIO()
            pil.save(buf, format="PNG")
            out.append(buf.getvalue())
        return out


def get_raster_backend(*, prefer_real: bool = True) -> RasterBackend:
    if prefer_real:
        try:
            import pypdfium2  # noqa: F401

            return PdfiumRasterBackend()
        except ImportError:
            pass
    return FakeRasterBackend()


def _estimate_pdf_pages(pdf_bytes: bytes) -> int:
    # Count /Type /Page occurrences (approximate)
    count = pdf_bytes.count(b"/Type /Page")
    # Exclude /Pages parent roughly
    count -= pdf_bytes.count(b"/Type /Pages")
    return max(1, count) if count > 0 else 1


def _minimal_png(width: int, height: int, *, seed: int = 0) -> bytes:
    """Uncompressed RGB PNG for tests (unique per seed)."""
    width = max(1, min(width, 64))
    height = max(1, min(height, 64))
    raw = b""
    for y in range(height):
        raw += b"\x00"
        for x in range(width):
            raw += bytes([(x + seed) % 256, (y + seed * 3) % 256, (seed * 7) % 256])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
