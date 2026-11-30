"""Title logo replacement (user's Korean logo art/logo_ko/exe45_title_logo_ko_224x135_v1.png), shared by stage 078.

The logo is baked into title BG1 (8bpp, 256 colours) together with the green streak background:
* tiles: LZ77 0x7CEFA4 (literal 0x0802911C), 4-byte size header + 574 tiles of 64 bytes, VRAM tile k = +4 + 64k;
* map: LZ77 0x7D36A4 (literal 0x08029120), 4-byte size header + 32x20 u16 entries (no flips, palette bank 0).
The palette is not one ROM block (only the first 16 colours match 0x7D3DC4), so it is taken from a Mesen dump of the
title screen (analysis/title_logo_v1/title_palette.bin, the same frame as poc/runtime/rt072-sav-01/step_004).

compose(): decode the 256x160 index image, find the old logo (edge flood fill through background-sample indices,
then 8-connected parts of 200+ px plus the ROCKMAN EXE line), erase it with the nearest background pixel in the same
column (the streaks are vertical), place the new art at the old box (6,1) and quantise every pixel with alpha >= 128
to the nearest colour among the indices the old logo used. cut() re-cuts the 32x20 cells into de-duplicated tiles.
"""
import json, struct
from PIL import Image
from build_visibility_poc import ROOT, sha
from gba_lz77_v1 import compress, decompress

TILES_AT, MAP_AT, TILES_PTR, MAP_PTR = 0x7CEFA4, 0x7D36A4, 0x2911C, 0x29120
ART = 'art/logo_ko/exe45_title_logo_ko_224x135_v1.png'
PALETTE = 'analysis/title_logo_v1/title_palette.bin'
BOX = (6, 1)
MAX_TILES = 574


def blobs(rom):
    tiles, _ = decompress(rom, TILES_AT);tmap, _ = decompress(rom, MAP_AT)
    if (len(tiles), len(tmap)) != (4 + MAX_TILES * 64, 4 + 1280):raise ValueError('title BG1 blob sizes')
    for b in (tiles, tmap):
        if (int.from_bytes(b[:4], 'little') >> 8) - 4 != len(b) - 4:raise ValueError('title BG1 inner size header')
    return tiles, tmap


def index_image(tiles, tmap):
    img = [[0] * 256 for _ in range(160)]
    for ty in range(20):
        for tx in range(32):
            e = struct.unpack_from('<H', tmap, 4 + 2 * (ty * 32 + tx))[0]
            if e & 0xFC00:raise ValueError('title BG1 flip/bank')
            t = 4 + (e & 0x3FF) * 64
            for y in range(8):img[ty * 8 + y][tx * 8:tx * 8 + 8] = tiles[t + y * 8:t + y * 8 + 8]
    return img


def old_logo(img):
    samp = [(x, y) for y in range(140, 160) for x in range(240)] + [(x, y) for y in range(160) for x in range(6)] + [(x, y) for y in range(8) for x in range(60)]
    bg = {img[y][x] for x, y in samp};seen = set();st = [(x, y) for x in range(240) for y in (0, 159)] + [(x, y) for y in range(160) for x in (0, 239)]
    while st:
        x, y = st.pop()
        if (x, y) in seen or not (0 <= x < 240 and 0 <= y < 160) or img[y][x] not in bg:continue
        seen.add((x, y));st += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    left = {(x, y) for y in range(160) for x in range(240)} - seen;comps = []
    while left:
        s = left.pop();c = {s};q = [s]
        while q:
            x, y = q.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    if n in left:left.discard(n);c.add(n);q.append(n)
        comps.append(c)
    line = lambda c: all(26 <= y <= 37 for _, y in c) and all(x <= 110 for x, _ in c)
    return set().union(*[c for c in comps if len(c) >= 200 or line(c)])


def compose(rom):
    tiles, tmap = blobs(rom);img = index_image(tiles, tmap);logo = old_logo(img)
    pal = (ROOT / PALETTE).read_bytes()
    rgb = [(lambda c: ((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31))(struct.unpack_from('<H', pal, 2 * i)[0]) for i in range(256)]
    inks = sorted({img[y][x] for x, y in logo})
    out = [list(r) for r in img]
    for x in range(240):
        col = [y for y in range(160) if (x, y) not in logo]
        for y in range(160):
            if (x, y) in logo:
                yy = min(col, key=lambda c: abs(c - y));out[y][x] = img[yy][x]
    art = Image.open(ROOT / ART).convert('RGBA')
    if art.size != (224, 135):raise ValueError('logo art size')
    cache = {}
    for y in range(art.height):
        for x in range(art.width):
            r, g, b, a = art.getpixel((x, y))
            if a < 128:continue
            k = (r, g, b)
            if k not in cache:cache[k] = min(inks, key=lambda i: (rgb[i][0] - r) ** 2 + (rgb[i][1] - g) ** 2 + (rgb[i][2] - b) ** 2)
            out[BOX[1] + y][BOX[0] + x] = cache[k]
    return tiles, tmap, img, out, rgb, inks


def cut(tiles, tmap, out):
    seen, data, entries = {}, bytearray(), []
    for ty in range(20):
        for tx in range(32):
            cell = bytes(b for y in range(8) for b in out[ty * 8 + y][tx * 8:tx * 8 + 8])
            if cell not in seen:seen[cell] = len(seen);data += cell
            entries.append(seen[cell])
    if len(seen) > MAX_TILES:raise ValueError('title logo needs %d tiles (max %d)' % (len(seen), MAX_TILES))
    new_tiles = ((4 + len(data)) << 8 | tiles[0]).to_bytes(4, 'little') + bytes(data)
    new_map = tmap[:4] + b''.join(e.to_bytes(2, 'little') for e in entries)
    return new_tiles, new_map, len(seen)


def blocks(rom):
    tiles, tmap, img, out, rgb, inks = compose(rom)
    new_tiles, new_map, count = cut(tiles, tmap, out)
    if index_image(new_tiles, new_map) != out:raise ValueError('title logo re-cut roundtrip')
    return compress(new_tiles), compress(new_map), dict(tiles=count, logo_indices=len(inks), raw_tiles_sha256=sha(new_tiles), raw_map_sha256=sha(new_map))


def preview(rom, path):
    tiles, tmap, img, out, rgb, inks = compose(rom)
    im = Image.new('RGB', (480, 160))
    for y in range(160):
        for x in range(240):im.putpixel((x, y), rgb[img[y][x]]);im.putpixel((240 + x, y), rgb[out[y][x]])
    im.resize((960, 320), Image.NEAREST).save(path)
