"""Minimal pure-standard-library PNG decoder/encoder (8-bit RGB output).

Supports non-interlaced PNG color types 0/2/3/4/6 at bit depths 1/2/4/8/16.
The decoder always returns an RGB24 byte string so downstream code does not
depend on alpha or palette details. The encoder exists for self-tests and for
writing diagnostic thumbnails without any third-party package.
"""
import struct
import zlib


class PngError(Exception):
    pass


def _paeth(a, b, c):
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter(raw, height, stride, bpp):
    out = bytearray()
    prev = bytearray(stride)
    i = 0
    n = len(raw)
    for _ in range(height):
        if i >= n:
            raise PngError("truncated image data")
        ft = raw[i]
        i += 1
        line = bytearray(raw[i:i + stride])
        if len(line) < stride:
            raise PngError("truncated scanline")
        i += stride
        if ft == 0:
            pass
        elif ft == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif ft == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif ft == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 255
        elif ft == 4:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                up = prev[x]
                ul = prev[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + _paeth(left, up, ul)) & 255
        else:
            raise PngError("unsupported filter type %d" % ft)
        out += line
        prev = line
    return out


def decode_png(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PngError("not a PNG file")
    pos = 8
    idat = bytearray()
    plte = None
    width = height = bitdepth = colortype = interlace = 0
    seen_ihdr = False
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            if len(chunk) < 13:
                raise PngError("bad IHDR")
            (width, height, bitdepth, colortype, comp, flt, interlace) = struct.unpack(
                ">IIBBBBB", chunk[:13])
            seen_ihdr = True
        elif ctype == b"PLTE":
            plte = chunk
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
    if not seen_ihdr or width <= 0 or height <= 0:
        raise PngError("missing IHDR")
    if interlace != 0:
        raise PngError("interlaced PNG is not supported")
    if comp != 0 or flt != 0:
        raise PngError("unsupported PNG compression/filter method")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colortype)
    if channels is None:
        raise PngError("unsupported color type %d" % colortype)
    if bitdepth not in (1, 2, 4, 8, 16):
        raise PngError("unsupported bit depth %d" % bitdepth)
    try:
        raw = zlib.decompress(bytes(idat))
    except Exception as exc:
        raise PngError("zlib decode failed: %s" % exc)
    bits_per_pixel = channels * bitdepth
    bpp = max(1, (bits_per_pixel + 7) // 8)
    stride = (width * bits_per_pixel + 7) // 8
    pixels = _unfilter(raw, height, stride, bpp)
    n = width * height
    rgb = bytearray(n * 3)
    if bitdepth == 8:
        if colortype == 2:
            rgb = bytearray(pixels[:n * 3])
        elif colortype == 6:
            for p in range(n):
                rgb[p * 3:p * 3 + 3] = pixels[p * 4:p * 4 + 3]
        elif colortype == 0:
            for p in range(n):
                v = pixels[p]
                rgb[p * 3] = v
                rgb[p * 3 + 1] = v
                rgb[p * 3 + 2] = v
        elif colortype == 4:
            for p in range(n):
                v = pixels[p * 2]
                rgb[p * 3] = v
                rgb[p * 3 + 1] = v
                rgb[p * 3 + 2] = v
        else:  # palette
            if plte is None:
                raise PngError("missing PLTE")
            for p in range(n):
                idx = pixels[p] * 3
                rgb[p * 3:p * 3 + 3] = plte[idx:idx + 3]
    elif bitdepth == 16:
        if colortype == 2:
            for p in range(n):
                rgb[p * 3] = pixels[p * 6]
                rgb[p * 3 + 1] = pixels[p * 6 + 2]
                rgb[p * 3 + 2] = pixels[p * 6 + 4]
        elif colortype == 6:
            for p in range(n):
                rgb[p * 3] = pixels[p * 8]
                rgb[p * 3 + 1] = pixels[p * 8 + 2]
                rgb[p * 3 + 2] = pixels[p * 8 + 4]
        elif colortype in (0, 4):
            step = 2 if colortype == 0 else 4
            for p in range(n):
                v = pixels[p * step]
                rgb[p * 3] = v
                rgb[p * 3 + 1] = v
                rgb[p * 3 + 2] = v
        else:
            raise PngError("16-bit palette PNG is not supported")
    else:
        per_byte = 8 // bitdepth
        mask = (1 << bitdepth) - 1
        for y in range(height):
            row = pixels[y * stride:(y + 1) * stride]
            for x in range(width):
                byte = row[(x * bitdepth) // 8]
                shift = 8 - bitdepth - ((x * bitdepth) % 8)
                val = (byte >> shift) & mask
                base = (y * width + x) * 3
                if colortype == 3:
                    if plte is None:
                        raise PngError("missing PLTE")
                    rgb[base:base + 3] = plte[val * 3:val * 3 + 3]
                else:
                    v = val * 255 // mask if mask else 0
                    rgb[base] = v
                    rgb[base + 1] = v
                    rgb[base + 2] = v
    return width, height, bytes(rgb)


def encode_png(width, height, rgb):
    """Encode RGB24 bytes into a PNG byte string (filter 0 scanlines)."""
    if len(rgb) < width * height * 3:
        raise PngError("rgb buffer too small")
    raw = bytearray()
    row = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(ctype, payload):
        return (struct.pack(">I", len(payload)) + ctype + payload +
                struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
