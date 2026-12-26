"""Checks index.html before it goes live. Usage: python3 tools/check.py  (needs playwright and chromium)"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright
root = pathlib.Path(__file__).resolve().parent.parent
U = (root / 'index.html').as_uri()
VIEWS = 'home grants deadlines government section-106 tax-relief guides new-kit claim-section-106 lottery pta-ready prepare about privacy'.split()
bad = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (390, 1300):
        g = b.new_page(viewport={'width': w, 'height': 900})
        g.on('pageerror', lambda e: bad.append('page error: ' + str(e)))
        for v in VIEWS:
            g.goto(f'{U}#{v}'); g.wait_for_timeout(200)
            t = g.inner_text('main')
            if len(t) < 200: bad.append(f'{v} {w}: page looks empty')
            if 'undefined' in t or 'NaN' in t or 'Invalid Date' in t: bad.append(f'{v} {w}: broken text')
            if g.evaluate('document.documentElement.scrollWidth') > w: bad.append(f'{v} {w}: scrolls sideways')
        g.goto(f'{U}#grants'); g.wait_for_timeout(200)
        for who in ('primary', 'secondary', 'pta', 'club', 'other', 'group'):
            g.fill('#pc', 'HR8'); g.select_option('#who', who); g.select_option('#need', 'community' if who != 'club' else 'sport')
            g.click('#find button'); g.wait_for_timeout(100)
            n = g.locator('#list article').count()
            if not n: bad.append(f'{who}: no grants found')
            if w == 390: print(who, n, 'grants')
        n = g.inner_text('#fc'); print(w, 'funds listed:', n)
        g.goto(f'{U}#deadlines'); g.wait_for_timeout(200)
        if g.locator('main article:visible').count() < 5: bad.append('deadlines: fewer than 5 dates')
    b.close()
print('FAILED\n' + '\n'.join(bad) if bad else 'ALL CHECKS PASSED'); sys.exit(bool(bad))
