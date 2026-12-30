"""Minimal pure-standard-library baseline JPEG decoder (8-bit, SOF0/SOF1).

Returns RGB24 bytes. Progressive JPEG (SOF2) and arithmetic coding are not
supported by this fallback; imgio.py tries Pillow and external decoders first
and reports an explicit partial status when nothing can decode the file.
"""
import math

ZIGZAG = [
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63,
]


class JpegError(Exception):
    pass


def _build_idct():
    # c[u][x] = alpha(u)/2 * cos((2x+1)u*pi/16)
    c = [[0.0] * 8 for _ in range(8)]
    for u in range(8):
        alpha = 1.0 / math.sqrt(2.0) if u == 0 else 1.0
        for x in range(8):
            c[u][x] = alpha / 2.0 * math.cos((2 * x + 1) * u * math.pi / 16.0)
    return c


_IDCT_C = _build_idct()


def _clamp8(v):
    if v < 0:
        return 0
    if v > 255:
        return 255
    return int(v + 0.5)


class _BitReader(object):
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.buf = 0
        self.bits = 0
        self.marker = None

    def _next_byte(self):
        d = self.data
        n = len(d)
        if self.pos >= n:
            return None
        b = d[self.pos]
        self.pos += 1
        if b == 0xFF:
            while self.pos < n and d[self.pos] == 0xFF:
                self.pos += 1
            if self.pos >= n:
                return None
            nb = d[self.pos]
            self.pos += 1
            if nb == 0x00:
                return 0xFF
            self.marker = nb
            return None
        return b

    def read_bit(self):
        if self.bits == 0:
            b = self._next_byte()
            if b is None:
                return 0
            self.buf = b
            self.bits = 8
        self.bits -= 1
        return (self.buf >> self.bits) & 1

    def read_bits(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | self.read_bit()
        return v

    def align_restart(self):
        self.bits = 0
        self.buf = 0
        self.marker = None
        d = self.data
        n = len(d)
        while self.pos < n:
            if d[self.pos] == 0xFF:
                j = self.pos + 1
                while j < n and d[j] == 0xFF:
                    j += 1
                if j < n and 0xD0 <= d[j] <= 0xD7:
                    self.pos = j + 1
                    return
                if j < n and d[j] == 0x00:
                    self.pos = j + 1
                    continue
            self.pos += 1


class _HuffTable(object):
    def __init__(self, counts, symbols):
        self.lookup = {}
        code = 0
        k = 0
        for length in range(1, 17):
            for _ in range(counts[length - 1]):
                self.lookup[(length, code)] = symbols[k]
                k += 1
                code += 1
            code <<= 1

    def decode(self, br):
        code = 0
        for length in range(1, 17):
            code = (code << 1) | br.read_bit()
            sym = self.lookup.get((length, code))
            if sym is not None:
                return sym
        raise JpegError("invalid huffman code")


def _extend(v, t):
    if t == 0:
        return 0
    if v < (1 << (t - 1)):
        return v - ((1 << t) - 1)
    return v


def _idct_block(coeffs, out, stride, ox, oy, block_w):
    """In-place inverse DCT of one 8x8 block into the component plane."""
    if not any(coeffs):
        # flat block at level 0 -> after the +128 level shift every sample is 128
        row_bytes = b"\x80" * 8
        for y in range(8):
            base = (oy + y) * stride + ox
            out[base:base + 8] = row_bytes
        return
    c = _IDCT_C
    tmp = [0.0] * 64
    for v in range(8):
        row = coeffs[v * 8:(v + 1) * 8]
        if not any(row):
            continue
        for x in range(8):
            s = 0.0
            for u in range(8):
                s += c[u][x] * row[u]
            tmp[v * 8 + x] = s
    for x in range(8):
        col = [tmp[v * 8 + x] for v in range(8)]
        for y in range(8):
            s = 0.0
            for v in range(8):
                if col[v]:
                    s += c[v][y] * col[v]
            out[(oy + y) * stride + ox + x] = _clamp8(s + 128.0)


def decode_jpeg(data):
    if data[:2] != b"\xff\xd8":
        raise JpegError("not a JPEG file")
    pos = 2
    n = len(data)
    qtables = {}
    htables = {}
    frame = None
    restart_interval = 0
    while pos < n:
        if data[pos] != 0xFF:
            pos += 1
            continue
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            break
        if pos + 2 > n:
            raise JpegError("truncated marker")
        length = (data[pos] << 8) | data[pos + 1]
        seg = data[pos + 2:pos + length]
        pos += length
        if marker == 0xDB:  # DQT
            i = 0
            while i < len(seg):
                pq = seg[i] >> 4
                tq = seg[i] & 15
                i += 1
                if pq == 0:
                    qtables[tq] = list(seg[i:i + 64])
                    i += 64
                else:
                    vals = []
                    for _ in range(64):
                        vals.append((seg[i] << 8) | seg[i + 1])
                        i += 2
                    qtables[tq] = vals
        elif marker in (0xC0, 0xC1):  # SOF0/SOF1 baseline
            if seg[0] != 8:
                raise JpegError("only 8-bit precision is supported")
            height = (seg[1] << 8) | seg[2]
            width = (seg[3] << 8) | seg[4]
            ncomp = seg[5]
            comps = []
            k = 6
            for _ in range(ncomp):
                cid = seg[k]
                hv = seg[k + 1]
                tq = seg[k + 2]
                comps.append({"id": cid, "h": hv >> 4, "v": hv & 15, "tq": tq})
                k += 3
            frame = {"width": width, "height": height, "comps": comps}
        elif marker == 0xC2:
            raise JpegError("progressive JPEG (SOF2) is not supported by the built-in decoder")
        elif marker == 0xC4:  # DHT
            i = 0
            while i < len(seg):
                tc = seg[i] >> 4
                th = seg[i] & 15
                i += 1
                counts = list(seg[i:i + 16])
                i += 16
                total = sum(counts)
                symbols = list(seg[i:i + total])
                i += total
                htables[(tc, th)] = _HuffTable(counts, symbols)
        elif marker == 0xDD:  # DRI
            restart_interval = (seg[0] << 8) | seg[1]
        elif marker == 0xDA:  # SOS
            if frame is None:
                raise JpegError("scan before frame header")
            ns = seg[0]
            scomps = []
            k = 1
            for _ in range(ns):
                cs = seg[k]
                tbl = seg[k + 1]
                scomps.append({"id": cs, "dc": tbl >> 4, "ac": tbl & 15})
                k += 2
            if pos >= n:
                raise JpegError("missing scan data")
            scan_start = pos
            _decode_scan(data, scan_start, frame, scomps, qtables, htables, restart_interval)
            # after scan only one scan is expected for baseline; break out
            return _to_rgb(frame)
        else:
            # APPn, COM, DNL, etc. are skipped
            continue
    if frame is None:
        raise JpegError("no frame header found")
    if frame.get("planes") is None:
        raise JpegError("no scan data found")
    return _to_rgb(frame)


def _decode_scan(data, start, frame, scomps, qtables, htables, restart_interval):
    width = frame["width"]
    height = frame["height"]
    comps = frame["comps"]
    by_id = {c["id"]: c for c in comps}
    max_h = max(c["h"] for c in comps)
    max_v = max(c["v"] for c in comps)
    mcu_cols = (width + 8 * max_h - 1) // (8 * max_h)
    mcu_rows = (height + 8 * max_v - 1) // (8 * max_v)
    for c in comps:
        cw = mcu_cols * c["h"] * 8
        ch = mcu_rows * c["v"] * 8
        c["plane_w"] = cw
        c["plane_h"] = ch
        c["plane"] = bytearray(cw * ch)
        c["pred"] = 0
    for sc in scomps:
        c = by_id[sc["id"]]
        c["dc_tbl"] = htables.get((0, sc["dc"]))
        c["ac_tbl"] = htables.get((1, sc["ac"]))
        if c["dc_tbl"] is None or c["ac_tbl"] is None:
            raise JpegError("missing huffman table")
        c["qt"] = qtables.get(c["tq"])
        if c["qt"] is None:
            raise JpegError("missing quantization table")
    br = _BitReader(data)
    br.pos = start
    mcu_count = 0
    zz = ZIGZAG
    for mrow in range(mcu_rows):
        for mcol in range(mcu_cols):
            if restart_interval and mcu_count > 0 and mcu_count % restart_interval == 0:
                br.align_restart()
                for c in comps:
                    c["pred"] = 0
            for c in comps:
                if "dc_tbl" not in c:
                    continue
                for by in range(c["v"]):
                    for bx in range(c["h"]):
                        coeffs = [0] * 64
                        t = c["dc_tbl"].decode(br)
                        diff = _extend(br.read_bits(t), t) if t else 0
                        c["pred"] += diff
                        coeffs[0] = c["pred"] * c["qt"][0]
                        k = 1
                        ac = c["ac_tbl"]
                        while k < 64:
                            rs = ac.decode(br)
                            r = rs >> 4
                            s = rs & 15
                            if s == 0:
                                if r == 15:
                                    k += 16
                                    continue
                                break
                            k += r
                            if k > 63:
                                break
                            v = _extend(br.read_bits(s), s)
                            pos_nat = zz[k]
                            coeffs[pos_nat] = v * c["qt"][k]
                            k += 1
                        ox = (mcol * c["h"] + bx) * 8
                        oy = (mrow * c["v"] + by) * 8
                        _idct_block(coeffs, c["plane"], c["plane_w"], ox, oy, c["plane_w"])
            mcu_count += 1
        if br.marker is not None and not (0xD0 <= br.marker <= 0xD7):
            break


def _to_rgb(frame):
    width = frame["width"]
    height = frame["height"]
    comps = frame["comps"]
    if len(comps) == 1:
        c = comps[0]
        plane = c["plane"]
        pw = c["plane_w"]
        ph = c["plane_h"]
        max_h = max(1, c["h"])
        max_v = max(1, c["v"])
        rgb = bytearray(width * height * 3)
        for y in range(height):
            sy = y * c["v"] // max_v
            if sy >= ph:
                sy = ph - 1
            row = sy * pw
            for x in range(width):
                sx = x * c["h"] // max_h
                if sx >= pw:
                    sx = pw - 1
                v = plane[row + sx]
                b = (y * width + x) * 3
                rgb[b] = v
                rgb[b + 1] = v
                rgb[b + 2] = v
        return width, height, bytes(rgb)
    if len(comps) != 3:
        raise JpegError("only 1 or 3 component JPEG is supported")
    yc, cb, cr = comps[0], comps[1], comps[2]
    max_h = max(c["h"] for c in comps)
    max_v = max(c["v"] for c in comps)
    rgb = bytearray(width * height * 3)
    yp, yw = yc["plane"], yc["plane_w"]
    bp, bw = cb["plane"], cb["plane_w"]
    rp, rw = cr["plane"], cr["plane_w"]
    yh, yv = yc["h"], yc["v"]
    bh, bv = cb["h"], cb["v"]
    rh, rv = cr["h"], cr["v"]
    for y in range(height):
        y_base = (y * yv // max_v) * yw
        b_base = (y * bv // max_v) * bw
        r_base = (y * rv // max_v) * rw
        out_row = y * width * 3
        for x in range(width):
            Y = yp[y_base + (x * yh // max_h)]
            Cb = bp[b_base + (x * bh // max_h)] - 128
            Cr = rp[r_base + (x * rh // max_h)] - 128
            R = Y + 1.402 * Cr
            G = Y - 0.344136 * Cb - 0.714136 * Cr
            B = Y + 1.772 * Cb
            o = out_row + x * 3
            rgb[o] = _clamp8(R)
            rgb[o + 1] = _clamp8(G)
            rgb[o + 2] = _clamp8(B)
    return width, height, bytes(rgb)
