"""Checks the built site before it goes live. Usage: python3 tools/check.py  (run tools/build_pages.py first)"""
import functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright
R = pathlib.Path(__file__).resolve().parent.parent
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *x): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(R)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f'http://127.0.0.1:{srv.server_port}'
PAGES = [u.replace('https://fundingclock.com', '') for u in re.findall(r'<loc>(.*?)</loc>', (R / 'sitemap.xml').read_text())] + ['/privacy/']
bad = []
def need(ok, msg):
    if not ok: bad.append(msg)
need(len(PAGES) >= 20, 'pages missing from the site map')
with sync_playwright() as p:
    b = p.chromium.launch()
    off = b.new_context(java_script_enabled=False).new_page(); titles = set()
    for u in PAGES:  # what a search engine reads without running the script
        off.goto(B + u); t = off.inner_text('main'); titles.add(off.title())
        need(len(t) > 300, f'{u}: almost no text without the script'); need(off.locator('h1').count() == 1, f'{u}: needs exactly one main heading')
        need(off.get_attribute('link[rel=canonical]', 'href') == 'https://fundingclock.com' + u, f'{u}: wrong official address'); need(off.get_attribute('meta[name=description]', 'content'), f'{u}: no description'); need(off.locator('meta[name=robots]').count() == 0, f'{u}: hidden from search engines')
        need(json.loads(off.text_content('script[type="application/ld+json"]'))['@graph'], f'{u}: no facts for search engines')
        if u in ('/primary-school/', '/secondary-school/', '/pta/', '/sports-club/', '/club/', '/community/'):
            need(off.locator('#hb-op li a').count() >= 10, f'{u}: grants missing without the script'); need(off.inner_text('h1').startswith('Grants for'), f'{u}: wrong heading')
    need(len(titles) == len(PAGES), 'two pages share a title')
    for w in (390, 1300):
        c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.on('pageerror', lambda e: bad.append('page error: ' + str(e)))
        for u in PAGES:
            g.goto(B + u); g.wait_for_timeout(150); t = g.inner_text('main')
            need(len(t) > 200, f'{u} {w}: looks empty'); need(not re.search(r'undefined|NaN|Invalid Date', t), f'{u} {w}: broken text')
            need(g.evaluate('document.documentElement.scrollWidth') <= w, f'{u} {w}: scrolls sideways')
            need(g.locator('main h1:visible').count() == 1, f'{u} {w}: wrong number of headings on show')
            for h in g.eval_on_selector_all('main a[href^="/"], header a[href^="/"]', 'e=>e.map(a=>a.getAttribute("href"))'): need(h in PAGES, f'{u}: link to missing page {h}')
        g.goto(B + '/grants/'); g.wait_for_timeout(150)
        for who in ('primary', 'secondary', 'pta', 'club', 'other', 'group'):
            g.fill('#pc', 'HR8'); g.select_option('#who', who); g.select_option('#need', 'community' if who != 'club' else 'sport')
            g.click('#find button'); g.wait_for_timeout(80); n = g.locator('#list article').count(); need(n, f'{who}: no grants found')
            if w == 390: print(who, n, 'grants')
        print(w, 'funds listed:', g.inner_text('#fc'))
        g.goto(B + '/deadlines/'); g.wait_for_timeout(150); need(g.locator('main article:visible').count() >= 5, 'deadlines: fewer than 5 dates')
        # moving around, going back, old links, finding a club, saved answers
        g.goto(B + '/'); g.wait_for_timeout(150); g.locator('.tabs a:visible, header a:visible').filter(has_text='Guides').first.click(); g.wait_for_timeout(100); need(g.url == B + '/guides/', 'menu link went to ' + g.url)
        g.go_back(); g.wait_for_timeout(100); need(g.locator('#qf').is_visible(), 'back button did not return home')
        g.goto(B + '/privacy/'); g.goto(B + '/#section-106'); g.wait_for_timeout(150); need(g.url == B + '/section-106/' and g.locator('#s6f').is_visible(), 'old link did not work: ' + g.url)
        g.goto(B + '/prepare/'); g.locator('textarea[data-q]').first.fill('Test answer'); g.goto(B + '/'); g.wait_for_timeout(100)
        g.fill('#mq', 'Ledbury Primary'); g.click('#mf button'); g.wait_for_selector('#mr li', timeout=8000); g.locator('#mr button').first.click(); g.wait_for_timeout(200)
        need(g.url == B + '/primary-school/?school=116702', 'choosing a school went to ' + g.url); need('Ledbury' in g.inner_text('main'), 'saved school not shown')
        g.goto(B + '/prepare/'); g.wait_for_timeout(100); need(g.locator('textarea[data-q]').first.input_value() == 'Test answer', 'saved answer was lost')
        c.close()
        # two places on one device: each keeps its own page and answers
        c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.on('pageerror', lambda e: bad.append('page error: ' + str(e)))
        g.goto(B + '/primary-school/?school=116702'); g.wait_for_timeout(500); g.goto(B + '/sports-club/'); g.wait_for_timeout(200); g.fill('#mq', 'Ledbury Cricket'); g.click('#mf button'); g.wait_for_selector('#mr li', timeout=8000); g.locator('#mr button').first.click(); g.wait_for_timeout(200)
        need('Ledbury Cricket' in g.inner_text('#hb-t'), 'two places: club not set'); need('Ledbury Primary' not in g.locator('#q-org').input_value() if g.locator('#q-org').count() else True, 'two places: answers mixed up')
        g.locator('[data-sw]:visible').first.click(); g.wait_for_timeout(200); need(g.inner_text('#hb-t') == 'Ledbury Primary School', 'two places: could not switch back'); c.close()
        # a typed-in club: its link carries the name, and nonsense names are dropped
        for nm, want in (('Ledbury+FC+Youth', 'Ledbury FC Youth'), ('Call+07700900123', 'Your sports club')):
            c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.goto(f'{B}/sports-club/?postcode=HR8#name={nm}'); g.wait_for_timeout(500); need(g.inner_text('#hb-t') == want, f'typed-in link {nm}: ' + g.inner_text('#hb-t')); c.close()
        # a football club never sees rowing-only grants
        c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.goto(B + '/sports-club/?postcode=HR8#name=Ledbury+FC+Youth'); g.wait_for_timeout(500); need(g.input_value('#hb-sp') == 'football', 'sport not read from the name'); need('Rowing Foundation' not in g.inner_text('main'), 'football club shown rowing grants')
        g.select_option('#hb-sp', 'any'); g.wait_for_timeout(200); need('Rowing Foundation' in g.inner_text('main'), 'every sport: rowing missing'); c.close()
        # short links: the name is in the preview, and each one lands on the right page
        for f, q, name, to in (('116702', '', 'Ledbury Primary School', '/primary-school/?school=116702'), ('116702', '?pta', 'Ledbury Primary School', '/pta/?school=116702&as=pta'), ('136803', '', 'John Masefield', '/secondary-school/?school=136803')):
            need(name in (R / f's/{f}.html').read_text(), f'short link {f}: no name'); c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.goto(f'{B}/s/{f}.html{q}'); g.wait_for_timeout(500); need(g.url == B + to and name in g.inner_text('#hb-t'), f'short link {f}{q} went to {g.url}'); c.close()
        # a shared link opens one school for someone new, and doesn't replace what someone else has saved
        c = b.new_context(viewport={'width': w, 'height': 900}); g = c.new_page(); g.on('pageerror', lambda e: bad.append('page error: ' + str(e)))
        g.goto(B + '/pta/?school=116702&as=pta'); g.wait_for_timeout(500); need(g.inner_text('#hb-t') == 'PTA at Ledbury Primary School', 'shared link did not open the school')
        need('£' in g.inner_text('#hb-s6'), 'shared link: no housing money'); g.goto(B + '/prepare/'); g.wait_for_timeout(200); need('116702' in g.locator('#q-org').input_value(), 'part 1 not filled in')
        g.goto(B + '/secondary-school/?school=136803'); g.wait_for_timeout(500); need(g.locator('#hb-bk').is_visible(), 'link replaced a saved school'); g.click('#hb-bk'); g.wait_for_timeout(200); need('PTA at Ledbury' in g.inner_text('#hb-t'), 'could not go back to own school')
        c.close()
    # email sign-up: nothing comes from EmailOctopus or Google until the button is pressed, and a blocked form says so
    for ok in (True, False):
        c = b.new_context(viewport={'width': 390, 'height': 900}); g = c.new_page(); seen = []; g.on('pageerror', lambda e: bad.append('page error: ' + str(e)))
        fake = "const s=document.querySelector('script[data-form]'),d=document.createElement('div');d.innerHTML='<form><input type=email aria-label=Email></form>';s.parentNode.insertBefore(d,s.nextSibling);s.remove()"
        g.route(re.compile(r'^https://'), lambda r: (seen.append(r.request.url), r.fulfill(content_type='text/javascript', body=fake) if ok and 'eocampaign1.com' in r.request.url else r.abort()))
        g.goto(B + '/pta/'); g.wait_for_timeout(300); need(not seen, 'email form loads before anyone asks for it'); g.click('#ml-b'); g.wait_for_timeout(600)
        need(any('eocampaign1.com' in u for u in seen), 'email form was not asked for')
        if ok: need(g.locator('#ml-f form').is_visible() and not g.locator('#ml-b').is_visible(), 'email form did not appear')
        else: need('didn’t load' in g.inner_text('#ml-s') and g.locator('#ml-b').is_enabled(), 'no message when the email form is blocked')
        g.goto(B + '/primary-school/'); g.wait_for_timeout(150); need(not g.locator('#hb-ml').is_visible(), 'email box on the wrong page'); c.close()
    # calendars people subscribe to: every one readable, and the button builds an address that exists
    cal = list((R / 'calendar').glob('*.ics')); need(len(cal) > 700, 'calendars missing')
    for f in cal:
        x = f.read_bytes().decode(); u = re.findall(r'^UID:(.*)', x, re.M)
        need(x.startswith('BEGIN:VCALENDAR\r\n') and x.endswith('END:VCALENDAR\r\n') and len(u) > 3, f'{f.name}: not a working calendar'); need(len(u) == len(set(u)), f'{f.name}: same date twice'); need(all(len(l.encode()) <= 75 for l in x.split('\r\n')), f'{f.name}: line too long')
    x = (R / 'calendar/pta-hr.ics').read_bytes().decode().replace('\r\n ', ''); need('Wiltshire' not in x and 'Lincolnshire' not in x, 'Hereford calendar shows other areas')
    c = b.new_context(viewport={'width': 390, 'height': 900}, permissions=['clipboard-read', 'clipboard-write']); g = c.new_page(); g.on('pageerror', lambda e: bad.append('page error: ' + str(e))); g.goto(B + '/deadlines/'); g.wait_for_timeout(200)
    g.fill('#csp', 'nonsense'); g.click('#csc'); need('Check the postcode' in g.inner_text('#csm'), 'calendar: bad postcode accepted')
    g.fill('#csp', 'hr8 2be'); g.select_option('#csw', 'pta'); g.click('#csc'); g.wait_for_timeout(100); u = g.evaluate('navigator.clipboard.readText()'); need(u == 'https://fundingclock.com/calendar/pta-hr.ics', 'calendar link was ' + u); c.close()
    b.close()
srv.shutdown()
print('FAILED\n' + '\n'.join(dict.fromkeys(bad)) if bad else 'ALL CHECKS PASSED'); sys.exit(bool(bad))
