"""Hero images (the post's LCP element) are shrunk to display width before commit."""
import io

from PIL import Image

from services.blog_generator import _compress_hero


def _noisy_jpeg(w, h):
    im = Image.effect_noise((w, h), 80).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=100)
    return buf.getvalue()


def test_resizes_to_display_width_and_shrinks():
    raw = _noisy_jpeg(1280, 853)
    out = _compress_hero(raw)
    assert len(out) < len(raw)
    assert Image.open(io.BytesIO(out)).size == (1120, 746)


def test_never_returns_larger_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (400, 200), "white").save(buf, "JPEG", quality=30)
    raw = buf.getvalue()
    assert len(_compress_hero(raw)) <= len(raw)
