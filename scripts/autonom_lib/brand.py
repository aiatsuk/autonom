"""The Autonom mark for the HTML pages this library writes.

One copy for every report. The path is the one in
``plugins/autonom/assets/autonom-mark.svg`` and is never redrawn; the Canvas
keeps its own copy in ``canvas-ui.mjs``, and a test holds the three together.
Both constants are fixed text: no page puts data into them.
"""
from __future__ import annotations

from urllib.parse import quote

# 380 units wide, centred on 0 0: a scalloped flower with a star cut out.
_MARK = "M148.5409 -58.43651A63 63 0 0 1 148.5409 58.43651A4 4 0 0 0 146.35513 63.71343A63 63 0 0 1 63.71343 146.35513A4 4 0 0 0 58.43651 148.5409A63 63 0 0 1 -58.43651 148.5409A4 4 0 0 0 -63.71343 146.35513A63 63 0 0 1 -146.35513 63.71343A4 4 0 0 0 -148.5409 58.43651A63 63 0 0 1 -148.5409 -58.43651A4 4 0 0 0 -146.35513 -63.71343A63 63 0 0 1 -63.71343 -146.35513A4 4 0 0 0 -58.43651 -148.5409A63 63 0 0 1 58.43651 -148.5409A4 4 0 0 0 63.71343 -146.35513A63 63 0 0 1 146.35513 -63.71343A4 4 0 0 0 148.5409 -58.43651ZM152.80049 -40.76896A136.88 136.88 0 0 0 41.76896 117.80049A136.88 136.88 0 0 0 -116.80049 6.76896A136.88 136.88 0 0 0 -5.76896 -151.80049A136.88 136.88 0 0 0 152.80049 -40.76896Z"

# Decorative: it stands beside the word Autonom, in the color of that text.
MARK_SVG = ('<svg class="mark" viewBox="-190 -190 380 380" width="14" height="14" '
            'aria-hidden="true" focusable="false">'
            f'<path fill="currentColor" fill-rule="evenodd" d="{_MARK}"/></svg>')

# The small brand tile for <link rel="icon">, on pages whose CSP allows data:
# images. Fully percent-encoded, so the page still holds no "http://".
FAVICON = "data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="15" fill="#9E1938"/>'
    '<path transform="translate(32 32) scale(.144)" fill="#FFE5E7" '
    f'fill-rule="evenodd" d="{_MARK}"/></svg>', safe="")
