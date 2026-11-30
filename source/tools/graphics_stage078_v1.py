"""Stage 078 (no new text units): title logo -> the user's Korean logo, over the 077 ROM.

User request 2026-11-30: replace the title with art/logo_ko/exe45_title_logo_ko_224x135_v1.png. title_logo_v1 composes
the new BG1 image and re-cuts it (573 of 574 tiles); the new tile and map blobs are LZ77 (VRAM-safe, inner size
header kept) appended after the predecessor's data and the two literals 0x0802911C / 0x08029120 are repointed.
The old blobs stay in place unused.
"""
import json
from build_visibility_poc import ROOT, sha
from gba_lz77_v1 import decompress
import title_logo_v1 as T

KEY = 'graphics078'
PREDECESSOR = 'poc/output/pending500_077_v1.gba'
TAG = ' graphic fix: '


def install(source, appended, key_patches, keymeta):
    path = ROOT / PREDECESSOR;meta = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
    base = path.read_bytes()
    if sha(base) != meta['output_sha256']:raise ValueError(KEY + ' predecessor hash')
    for at, blob in ((T.TILES_PTR, T.TILES_AT), (T.MAP_PTR, T.MAP_AT)):
        if source[at:at + 4] != (0x08000000 + blob).to_bytes(4, 'little') or base[at:at + 4] != source[at:at + 4]:raise ValueError(KEY + ' title literal %X' % at)
    art = (ROOT / T.ART).read_bytes();pal = (ROOT / T.PALETTE).read_bytes()
    tiles_lz, map_lz, info = T.blocks(source)
    appended = bytearray(appended);placed = {}
    for name, blob in (('tiles', tiles_lz), ('map', map_lz)):
        appended.extend(b'\xff' * (-(len(source) + len(appended)) % 4))
        placed[name] = dict(offset=len(source) + len(appended), size=len(blob), sha256=sha(blob));appended.extend(blob)
    regions = [(T.TILES_PTR, (0x08000000 + placed['tiles']['offset']).to_bytes(4, 'little'), 'title BG1 tiles -> Korean logo blob'),
               (T.MAP_PTR, (0x08000000 + placed['map']['offset']).to_bytes(4, 'little'), 'title BG1 map -> Korean logo blob')]
    patches = list(key_patches);out = []
    for o, final, reason in regions:
        patches.append((o, final, KEY + TAG + reason))
        out.append(dict(offset=o, size=4, reason=reason, preceding_hex=base[o:o + 4].hex(), final_hex=final.hex(), base_hex=source[o:o + 4].hex()))
    keymeta = dict(keymeta)
    keymeta[KEY] = dict(predecessor=PREDECESSOR, predecessor_sha256=meta['output_sha256'], graphics=out, blobs=placed, logo=info,
                        art=dict(path=T.ART, sha256=sha(art)), palette=dict(path=T.PALETTE, sha256=sha(pal)),
                        runtime='pending emulator check: title screen shows the Korean logo')
    return bytes(appended), patches, keymeta


def predecessor_view(source, target, keymeta):
    target = bytearray(target)
    for r in keymeta[KEY]['graphics']:
        o, n = r['offset'], r['size']
        if target[o:o + n] != bytes.fromhex(r['final_hex']):raise ValueError(KEY + ' region final %X' % o)
        target[o:o + n] = bytes.fromhex(r['preceding_hex'])
    return bytes(target)


def verify(source, target, keymeta):
    k = keymeta[KEY]
    for r in k['graphics']:
        if target[r['offset']:r['offset'] + r['size']] != bytes.fromhex(r['final_hex']):raise ValueError(KEY + ' region bytes')
    for name, field in (('tiles', 'raw_tiles_sha256'), ('map', 'raw_map_sha256')):
        b = k['blobs'][name]
        if sha(target[b['offset']:b['offset'] + b['size']]) != b['sha256'] or sha(decompress(target, b['offset'])[0]) != k['logo'][field]:raise ValueError(KEY + ' blob ' + name)
    return True
