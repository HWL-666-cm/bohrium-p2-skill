"""Image loading with a layered backend strategy.

Layer order:
  1. Pillow, when installed.
  2. Built-in pure-Python decoders (PNG via zlib, baseline JPEG).
  3. External command line decoders, if present (ffmpeg / djpeg).

Every fallback failure is collected into the returned diagnostics so the
caller can record honest limitations instead of crashing.
"""
import os
import subprocess
import tempfile

try:
    import png_codec
    import jpeg_codec
except Exception:  # pragma: no cover - package import fallback
    from . import png_codec  # type: ignore
    from . import jpeg_codec  # type: ignore


class ImageDecodeError(Exception):
    pass


def sniff_format(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:2] == b"\xff\xd8":
        return "jpeg"
    if data[:2] == b"BM":
        return "bmp"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return "unknown"


def _try_pillow(path, log):
    try:
        from PIL import Image  # type: ignore
    except Exception:
        return None
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            log.append("decoder=pillow")
            return im.width, im.height, im.tobytes()
    except Exception as exc:
        log.append("pillow_failed=%s" % str(exc)[:120])
        return None


def _try_builtin(data, fmt, log):
    if fmt == "png":
        try:
            w, h, rgb = png_codec.decode_png(data)
            log.append("decoder=builtin_png")
            return w, h, rgb
        except Exception as exc:
            log.append("builtin_png_failed=%s" % str(exc)[:120])
    if fmt == "jpeg":
        try:
            w, h, rgb = jpeg_codec.decode_jpeg(data)
            log.append("decoder=builtin_jpeg")
            return w, h, rgb
        except Exception as exc:
            log.append("builtin_jpeg_failed=%s" % str(exc)[:120])
    return None


def _try_external(path, fmt, log):
    tmpdir = tempfile.mkdtemp(prefix="digitize_io_")
    out_png = os.path.join(tmpdir, "converted.png")
    candidates = []
    if fmt == "jpeg":
        candidates.append(["djpeg", "-pnm", path])
    candidates.append(["ffmpeg", "-y", "-loglevel", "error", "-i", path, out_png])
    for cmd in candidates:
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25)
        except Exception:
            continue
        if cmd[0] == "djpeg" and proc.returncode == 0 and proc.stdout[:2] == b"P6":
            parsed = _parse_pnm(proc.stdout)
            if parsed:
                log.append("decoder=djpeg")
                return parsed
        if os.path.exists(out_png) and os.path.getsize(out_png) > 0:
            with open(out_png, "rb") as fh:
                out_data = fh.read()
            if out_data[:8] == b"\x89PNG\r\n\x1a\n":
                try:
                    w, h, rgb = png_codec.decode_png(out_data)
                    log.append("decoder=ffmpeg")
                    return w, h, rgb
                except Exception as exc:
                    log.append("ffmpeg_png_decode_failed=%s" % str(exc)[:100])
    return None


def _parse_pnm(data):
    if data[:2] != b"P6":
        return None
    i = 2
    vals = []
    n = len(data)
    while len(vals) < 3 and i < n:
        while i < n and data[i] in b" \t\r\n":
            i += 1
        if i < n and data[i] == 35:  # '#'
            while i < n and data[i] != 10:
                i += 1
            continue
        j = i
        while j < n and 48 <= data[j] <= 57:
            j += 1
        if j == i:
            break
        vals.append(int(data[i:j]))
        i = j
    if len(vals) < 3:
        return None
    w, h, maxv = vals[:3]
    i += 1
    if maxv != 255:
        return None
    rgb = data[i:i + w * h * 3]
    if len(rgb) < w * h * 3:
        return None
    return w, h, bytes(rgb)


def load_image(path):
    """Return (width, height, rgb_bytes, diagnostics_list)."""
    log = []
    if not os.path.exists(path):
        raise ImageDecodeError("image not found: %s" % path)
    with open(path, "rb") as fh:
        data = fh.read()
    if not data:
        raise ImageDecodeError("empty image file")
    fmt = sniff_format(data)
    log.append("format=%s" % fmt)
    res = _try_pillow(path, log)
    if res is None:
        res = _try_builtin(data, fmt, log)
    if res is None:
        res = _try_external(path, fmt, log)
    if res is None:
        raise ImageDecodeError("cannot decode image (%s): %s" % (fmt, "; ".join(log)))
    return res[0], res[1], res[2], log
