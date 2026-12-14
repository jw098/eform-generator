#!/usr/bin/env python3
"""Builds eForm_Generator_online.html, the online edition, from eForm_Generator.html.

eForm_Generator.html embeds its libraries (pdf.js with its worker and fonts, JSZip, Tesseract.js
with its worker, OCR engine and English data), about 11 MB, so it works offline. The online
edition is the same app with those blocks emptied: each names where its file is downloaded
from instead, jsDelivr first and unpkg if it can't be reached (both serve the npm packages),
and the file's hash, which the browser checks before using it. It is about 0.6 MB.

The embedded copies are the npm packages' files, unmodified, so the online edition downloads
the same bytes and finds the same fields. This script checks that: a text file's embedded
copy must match the package file it names (LIBRARIES' text hash, of the file without the
blank lines around it, as the page embeds it); a binary file (base64) is hashed as it is.
A library updated in eForm_Generator.html needs its entry here updated too.

    python3 tools/build_online.py           writes eForm_Generator_online.html
    python3 tools/build_online.py --check   fails if eForm_Generator_online.html isn't up to date
"""
import base64, hashlib, html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE, TARGET = ROOT / 'eForm_Generator.html', ROOT / 'eForm_Generator_online.html'
CDNS = ['https://cdn.jsdelivr.net/npm/{package}/{path}', 'https://unpkg.com/{package}/{path}']

# Each embedded block, by its id: its npm package and file, and how it is embedded.
#   script: a library the page runs as it loads (becomes <script src>)
#   text:   a file the app reads as text (pdf.js's and Tesseract's workers, the OCR engine)
#   base64: a binary file, embedded in base64 (the English data)
#   folder: files embedded as JSON, base64 by file name, from a folder (pdf.js's fonts)
# integrity: the published file's SRI hash; text: sha256 of the file without the blank lines
# around it (what the page embeds), to check the embedded copy is that file
LIBRARIES = {
    'pdfjsScript': dict(kind='script', package='pdfjs-dist@3.11.174', path='build/pdf.min.js',
        integrity='sha384-/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e',
        text='5b5799e6f8c680663207ac5b42ee14eed2a406fa7af48f50c154f0c0b1566946'),
    'jszipScript': dict(kind='script', package='jszip@3.10.1', path='dist/jszip.min.js',
        integrity='sha384-+mbV2IY1Zk/X1p/nWllGySJSUN8uMs+gUAN10Or95UBH0fpj6GfKgPmgC5EXieXG',
        text='acc7e41455a80765b5fd9c7ee1b8078a6d160bbbca455aeae854de65c947d59e'),
    'pdfjsWorkerSource': dict(kind='text', package='pdfjs-dist@3.11.174', path='build/pdf.worker.min.js',
        integrity='sha384-SnzOobpRMLXZ52iJvZm/C0fYw0OQemTXzTjIsdsfMcrCtCEe9qgzxTd3RSklO5x2',
        text='feabdf309770ed24bba31a5467836cdc8cf639c705af27d52b585b041bb8527b'),
    'pdfjsStandardFonts': dict(kind='folder', package='pdfjs-dist@3.11.174', path='standard_fonts/'),
    'tesseractScript': dict(kind='script', package='tesseract.js@5.1.1', path='dist/tesseract.min.js',
        integrity='sha384-GJqSu7vueQ9qN0E9yLPb3Wtpd7OrgK8KmYzC8T1IysG1bcvxvIO4qtYR/D3A991F',
        text='a8e29918d098b2b06e1012bdaeffb4aec0445c5d5654709023e0bd1f442a80e8'),
    'tesseractWorkerSource': dict(kind='text', package='tesseract.js@5.1.1', path='dist/worker.min.js',
        integrity='sha384-zxn+VqofFzXpH99dUb3fa4ywoSBQJPy6/6oEaJHPlblZXr53a0g1Jl6720vgSzB7',
        text='aca1229639fc9907d86f96e825955a2b7c5716d17f3bc3acd71f9c7ab66181fc'),
    'tesseractCoreSource': dict(kind='text', package='tesseract.js-core@5.1.1', path='tesseract-core-simd-lstm.wasm.js',
        integrity='sha384-YM1G+zaWYy9VSRP2C101LCgzh7n3Hqb6OEm9qDoZYgCADsni3nnECskC3WialQB7',
        text='37e0b891face180c4dc673c9a519f69c2d0b6024e8ddea975a96c8d7a562e8d9'),
    'tesseractEngData': dict(kind='base64', package='@tesseract.js-data/eng@1.0.0', path='4.0.0_best_int/eng.traineddata.gz'),
}

# Words of the page that speak of the libraries as embedded, as they read in the online edition
WORDING = [
    ('(embedded in this file)', '(downloaded from jsDelivr or unpkg)', 3),
    ('''  OFFLINE SINGLE-FILE EDITION: pdf.js (with its worker and standard fonts), JSZip and
  Tesseract.js (with its engine and English data) are embedded below, unmodified, so this
  one file works with no internet and no other files.''',
     '''  ONLINE EDITION, built from eForm_Generator.html by tools/build_online.py: pdf.js (with its
  worker and standard fonts), JSZip and Tesseract.js (with its engine and English data) are
  downloaded, unmodified, from jsDelivr (or unpkg), each checked against its hash.
  eForm_Generator.html is the same app with them embedded, for use offline. Don't edit this
  file: edit eForm_Generator.html and build it again.''', 1),
    ('<!-- Embedded, unmodified:', '<!-- Downloaded, unmodified (from jsDelivr, or unpkg):', 2),
    ('## 1. Embedded in this file (the app)', '## 1. Used by the app (downloaded)', 1),
    ('All are embedded unmodified, so the app works offline with no other files.',
     'All are downloaded unmodified from jsDelivr (cdn.jsdelivr.net), or unpkg (unpkg.com) if it '
     "can't be reached, each checked against its hash. eForm_Generator.html is the same app with "
     'them embedded, for use offline.', 1),
    ('| cdnjs (Cloudflare) |',
     '| jsDelivr, or unpkg | The app\'s libraries, when it opens (pdf.js, JSZip, Tesseract.js) and when it first needs '
     'the others (pdf.js\'s worker and fonts when a PDF is opened, the OCR engine and English data when Auto Detect '
     'reads words) | The computer\'s IP address and browser, as for any web request; nothing is uploaded: no form or '
     'patient data |\n| cdnjs (Cloudflare) |', 1),
    ('eng.traineddata (tessdata_best_int, Apache-2.0) as base64.', 'eng.traineddata (tessdata_best_int, Apache-2.0).', 1),
    ('Embedded as base64 (id="tesseractEngData").', 'Downloaded from its npm package (id="tesseractEngData").', 1),
]

sri = lambda data: 'sha384-' + base64.b64encode(hashlib.sha384(data).digest()).decode()
attr = lambda value: html.escape(value, quote=True)


def build(source):
    """The online edition's HTML, from the offline edition's"""
    out = source
    for block_id, lib in LIBRARIES.items():
        urls = [cdn.format(package=lib['package'], path=lib['path']) for cdn in CDNS]
        found = re.search(r'<script(?P<attrs>[^>]*\bid="%s"[^>]*)>(?P<body>.*?)</script>' % re.escape(block_id), out, re.S)
        if not found:
            sys.exit(f'{SOURCE.name} has no <script id="{block_id}">')
        attrs, body = found.group('attrs'), found.group('body')
        if lib['kind'] in ('script', 'text'):
            if hashlib.sha256(body.strip().encode()).hexdigest() != lib['text']:
                sys.exit(f'{block_id} in {SOURCE.name} isn\'t {lib["package"]}/{lib["path"]}: '
                         'update its entry in tools/build_online.py (path, integrity, text hash)')
        if lib['kind'] == 'script':
            tag = (f'<script id="{block_id}" src="{urls[0]}" integrity="{lib["integrity"]}" crossorigin="anonymous" '
                   f'data-src="{" ".join(urls)}" onerror="loadFromNextSource(this)"></script>')
        elif lib['kind'] == 'text':
            tag = f'<script{attrs} data-src="{" ".join(urls)}" data-integrity="{lib["integrity"]}"></script>'
        elif lib['kind'] == 'base64':
            tag = f'<script{attrs} data-src="{" ".join(urls)}" data-integrity="{sri(base64.b64decode(body.strip()))}"></script>'
        else:
            files = {name: sri(base64.b64decode(data)) for name, data in json.loads(body).items()}
            tag = f'<script{attrs} data-src="{" ".join(urls)}" data-integrity="{attr(json.dumps(files))}"></script>'
        out = out[:found.start()] + tag + out[found.end():]
    for old, new, count in WORDING:
        if out.count(old) != count:
            sys.exit(f'expected {count} of {old[:60]!r} in {SOURCE.name}, found {out.count(old)}: update WORDING in tools/build_online.py')
        out = out.replace(old, new)
    return out


if __name__ == '__main__':
    built = build(SOURCE.read_text(encoding='utf-8'))
    if '--check' in sys.argv[1:]:
        if not TARGET.exists() or TARGET.read_text(encoding='utf-8') != built:
            sys.exit(f'{TARGET.name} isn\'t up to date: run python3 tools/build_online.py and commit it')
        print(f'{TARGET.name} is up to date')
    else:
        TARGET.write_text(built, encoding='utf-8')
        print(f'wrote {TARGET.name}: {len(built.encode()):,} bytes (from {SOURCE.stat().st_size:,})')
