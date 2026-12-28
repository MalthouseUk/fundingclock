"""Builds the live pages from src/site.html, the one file to edit.
Usage: python3 tools/build_pages.py   (needs playwright and chromium)
Writes index.html, one folder per page, assets/ and sitemap.xml. Never edit those by hand."""
import datetime, functools, hashlib, http.server, json, pathlib, re, shutil, sys, threading
from playwright.sync_api import sync_playwright

R = pathlib.Path(__file__).resolve().parent.parent
S = 'https://fundingclock.com/'
t = (R / 'src/site.html').read_text(encoding='utf-8')

def data(i):
    global t
    m = re.search(rf'<script type="text/plain" id="{i}">(.*?)</script>\n?', t, re.S)
    t = t[:m.start()] + t[m.end():]
    return m.group(1)
po, la, clubs, schools = (data(i) for i in ('podata', 'ladata', 'cdata', 'sdata'))
a = t.rindex('<script>'); js = t[a + 8:t.index('</script>', a)]; t = t[:a] + t[t.index('</script>', a) + 9:]
css = '\n'.join(re.findall(r'<style>(.*?)</style>', t, re.S)); t = re.sub(r'<style>.*?</style>\n?', '', t, flags=re.S)
a, b = t.index('<main>') + 6, t.index('</main>'); main = t[a:b]; before, after = t[:a], t[b:]
PAGES = re.findall(r"(?:^|\n|\{)'?([\w-]+)'?:\['((?:[^'\\]|\\.)*)','((?:[^'\\]|\\.)*)'\]", js[js.index('const PT={'):js.index('function names(){')])
IDS = [p[0] for p in PAGES]
assert 'home' in IDS and len(IDS) >= 20, IDS

def link(h):  # "#page" links become real addresses
    return re.sub(r'href="#([\w-]+)"', lambda m: f'href="/{"" if m[1] == "home" else m[1] + "/"}"' if m[1] in IDS else m[0], h)
A = R / 'assets'; shutil.rmtree(A, ignore_errors=True); A.mkdir()
places = schools + '\f' + clubs
ver = lambda x: hashlib.sha256(x.encode()).hexdigest()[:10]
(A / 'places.txt').write_text(places, encoding='utf-8')
# Official facts for each school, split by the first three digits of its number so a shared link loads one small file
facts = (R / 'src/schools.txt').read_text(encoding='utf-8'); (A / 's').mkdir()
for k in sorted({l[:3] for l in facts.split('\n') if l}): (A / 's' / f'{k}.txt').write_text('\n'.join(l for l in facts.split('\n') if l.startswith(k)), encoding='utf-8')
boot = 'window.FCV=' + json.dumps({'main': link(main), 'po': po, 'la': la, 'places': '/assets/places.txt?v=' + ver(places), 'sch': '/assets/s/*.txt?v=' + ver(facts)}, ensure_ascii=False).replace('\u2028', '\\u2028').replace('\u2029', '\\u2029') + ''';
document.querySelector('main').innerHTML=FCV.main;
for(const[i,k]of[['podata','po'],['ladata','la']]){const e=document.createElement('script');e.type='text/plain';e.id=i;e.textContent=FCV[k];document.body.append(e)}
'''
app = boot + js
(A / 'site.js').write_text(app, encoding='utf-8'); (A / 'site.css').write_text(css, encoding='utf-8')
before = before.replace('</head>', f'<link rel="stylesheet" href="/assets/site.css?v={ver(css)}">\n<script defer src="/assets/site.js?v={ver(app)}"></script>\n</head>', 1)
assert 'site.js' in before
esc = lambda x: x.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;')

# The page's visible words, used to tell search engines when a page really changed
words = lambda h: ' '.join(re.sub(r'<[^>]+>', ' ', h[h.index('<main>'):h.index('</main>')]).split())
where = lambda i: (R if i == 'home' else R / i) / 'index.html'
was = {i: words(where(i).read_text(encoding='utf-8')) for i in IDS if where(i).exists()}
sm = R / 'sitemap.xml'; dated = dict(re.findall(r'<loc>(.*?)</loc><lastmod>(.*?)</lastmod>', sm.read_text())) if sm.exists() else {}
GUIDES = ['new-kit', 'claim-section-106', 'lottery', 'pta-ready']

def facts_for_search(i, title, desc, u):  # tells search engines what the page is and where it sits
    name = title.split(' | ')[0]; org = {'@type': 'Organization', 'name': 'Funding Clock', 'url': S}
    if i == 'home': g = [{'@type': 'WebSite', 'name': 'Funding Clock', 'url': S, 'description': desc, 'inLanguage': 'en-GB', 'publisher': org}]
    else:
        trail = [('Home', S)] + ([('Guides', S + 'guides/')] if i in GUIDES else []) + [(name, u)]
        g = [{'@type': 'WebPage', 'name': name, 'url': u, 'description': desc, 'inLanguage': 'en-GB', 'publisher': org},
             {'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': n, 'name': a, 'item': b} for n, (a, b) in enumerate(trail, 1)]}]
    return '<script type="application/ld+json">' + json.dumps({'@context': 'https://schema.org', '@graph': g}, ensure_ascii=False).replace('<', '\\u003c') + '</script>\n'

def page(i, title, desc, body):
    title, desc = title.replace("\\'", "'"), desc.replace("\\'", "'")
    u = S + ('' if i == 'home' else i + '/')
    h = link(before)
    h = re.sub(r'<title>.*?</title>', lambda m: f'<title>{esc(title)}</title>', h, count=1, flags=re.S)
    h = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m[1] + esc(desc), h, count=1)
    h = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + u, h, count=1)
    h = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m[1] + u, h, count=1)
    if i != 'home':
        h = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m[1] + esc(title), h, count=1)
        h = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m[1] + esc(desc), h, count=1)
    h = h.replace('</head>', facts_for_search(i, title, desc, u) + '</head>', 1)
    d = R if i == 'home' else R / i
    d.mkdir(exist_ok=True); (d / 'index.html').write_text(h + body + link(after), encoding='utf-8')

for i, ti, de in PAGES: page(i, ti, de, '')
# Take a copy of each finished page, so search engines can read it without running the script.
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(R)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLEAN = '''()=>{const m=document.querySelector('main').cloneNode(true),q=s=>[...m.querySelectorAll(s)];
q('.dn,#tl,#dwk,#mecard,dialog,#dt').forEach(e=>e.innerHTML='');q('.ug,.dw b,.sb').forEach(e=>e.remove());
const w=document.createTreeWalker(m,4),l=[];while(w.nextNode())l.push(w.currentNode);
l.forEach(n=>{n.data=n.data.replace(/\\b\\d+ days? (left|away)\\b|^\\s*(Today|Tomorrow)\\s*$/g,'')});
q('.view[hidden],#hb-d2,#hb-s6').forEach(e=>e.remove());return m.innerHTML}'''
bad = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for i, ti, de in PAGES:
        g = b.new_context(viewport={'width': 390, 'height': 900}).new_page(); g.on('pageerror', lambda e: bad.append(f'{i}: {e}'))
        g.goto(f'http://127.0.0.1:{srv.server_port}/' + ('' if i == 'home' else i + '/')); g.wait_for_timeout(250)
        body = g.evaluate(CLEAN)
        if g.title() != ti.replace("\\'", "'"): bad.append(f'{i}: wrong title {g.title()}')
        if len(body) < 1500: bad.append(f'{i}: page looks empty')
        page(i, ti, de, body); g.context.close()
    # Calendars people subscribe to: calendar/<who>-<postcode area>.ics
    g = b.new_page(); g.goto(f'http://127.0.0.1:{srv.server_port}/deadlines/'); g.wait_for_timeout(250); feeds = g.evaluate('fcFeeds()')
    if len(feeds) < 700: bad.append(f'only {len(feeds)} calendars')
    C = R / 'calendar'; C.mkdir(exist_ok=True)
    for k, x in feeds.items():
        if not x.startswith('BEGIN:VCALENDAR') or re.search(r'undefined|NaN|Invalid', x): bad.append(f'calendar {k} is broken')
        (C / f'{k}.ics').write_bytes(x.encode())
    b.close()
srv.shutdown()
# One small file per school and club, so a link pasted into WhatsApp or Facebook shows its name. It sends people on to the real page.
# Keep out anything that changes week to week, or every file changes with it.
D = R / 's'; shutil.rmtree(D, ignore_errors=True); D.mkdir()
def stub(f, name, where, to, pta=''):
    n = esc(name); ti = f'Grants for {n}'; de = f'Open grants and closing dates for {n}{esc(where)}. Free, from Funding Clock, an independent guide.'
    go = f"location.replace(/pta/.test(location.search)?'{pta}':'{to}')" if pta else f"location.replace('{to}'+(/^\\?sport=[a-z]+$/.test(location.search)?'&'+location.search.slice(1):''))"
    (D / f'{f}.html').write_text(f'<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><meta name="referrer" content="no-referrer"><title>{ti} | Funding Clock</title><meta name="description" content="{de}"><meta property="og:type" content="website"><meta property="og:site_name" content="Funding Clock"><meta property="og:url" content="{S}s/{f}"><meta property="og:title" content="{ti}"><meta property="og:description" content="{de}"><meta property="og:image" content="{S}share.png"><meta name="twitter:card" content="summary_large_image"><script>{go}</script></head><body><p><a href="{to}">{ti}</a></p></body></html>', encoding='utf-8')
SEC = set('sbcXA'); n = 0
for l in facts.split('\n'):
    if not l: continue
    x = l.split('~'); town = x[5].title() if x[5].isupper() else x[5]
    stub(x[0], x[1], f' in {town} and its PTA' if town else ' and its PTA', f'/{"secondary" if x[4] in SEC else "primary"}-school/?school={x[0]}', f'/pta/?school={x[0]}&as=pta'); n += 1
seen = set()
for l in clubs.split('\n'):
    o, _, x = l.rstrip('\r').partition('\t')
    for c in x.split('|') if o and x else []:
        g = re.sub(r'[^a-z0-9]+', '-', re.sub(r"[’'.]", '', c.lower())).strip('-') + '-' + o.lower()
        if g in seen: continue
        seen.add(g); stub('c-' + g, c, f' in the {o} area', f'/sports-club/?club={g}'); n += 1
if n < 20000: bad.append(f'only {n} share links')
today = datetime.date.today().isoformat()
def changed(i):
    u = S + ('' if i == 'home' else i + '/')
    return dated[u] if u in dated and was.get(i) == words(where(i).read_text(encoding='utf-8')) else today
sm.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(f'<url><loc>{S}{"" if i == "home" else i + "/"}</loc><lastmod>{changed(i)}</lastmod></url>\n' for i in IDS if i != 'privacy') + '</urlset>\n')
(R / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nDisallow: /src/\nDisallow: /tools/\n\nSitemap: {S}sitemap.xml\n')
print(('FAILED\n' + '\n'.join(bad)) if bad else f'BUILT {len(IDS)} pages'); sys.exit(bool(bad))
