"""Print which funds to re-check today, and which region to search for new ones.
Usage: python3 tools/rota.py [YYYY-MM-DD]"""
import re, sys, os, datetime as D
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
s = open(os.path.join(root, 'src/site.html'), encoding='utf-8').read()
today = D.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else D.date.today()
MID = {'HR','WR','GL','SY','TF','WV','WS','DY','B','CV','ST'}
DAYS = ['UK-wide funds schools can use', 'other UK-wide funds', 'England-wide funds',
        'the Midlands, Herefordshire and Gloucestershire', 'the rest of England, county by county',
        'Scotland and Northern Ireland', 'Wales, and funds that are closed']
REG = ['Bristol, Somerset and Wiltshire', 'Devon and Cornwall', 'Wales', 'West Midlands, Shropshire and Staffordshire',
       'East Midlands', 'East of England', 'London', 'Kent, Surrey and Sussex', 'Hampshire, Dorset, Oxfordshire, Berkshire and Buckinghamshire',
       'North West', 'Yorkshire and the Humber', 'North East and Cumbria', 'Scotland', 'Northern Ireland',
       'Herefordshire, Worcestershire and Gloucestershire']
ck = {}
m = re.search(r'const CK=\{(.*?)\}', s)
for k, v in re.findall(r"(\w+):'([^']+)'", m.group(1)): ck[k] = D.datetime.strptime(v, '%d %B %Y').date()
def get(l, k):
    m = re.search(r'''(?:^\{|[,{ ])"?%s"?: ?(?:'([^']*)'|"([^"]*)"|(\[[^\]]*\])|(\w+))''' % k, l)
    return next((x for x in m.groups() if x is not None), '') if m else ''
F = []
for l in s.split('\n'):
    if re.match(r'''\{(?:id:'|"id": ?")\w+''', l) and get(l, 'n') and get(l, 'at'):
        at, who, pa = get(l, 'at'), get(l, 'who'), set(re.findall(r"[A-Z]{1,2}", get(l, 'pa')))
        shut = get(l, 'st') == 'Closed'
        d = (6 if shut or at == 'W' else (3 if pa & MID else 4) if pa and 'E' in at else
             (0 if 'primary' in who or 'secondary' in who or 'SC' in who or 'ALL' in who else 1) if 'E' in at and 'S' in at else
             2 if 'E' in at else 5)
        F.append(dict(id=get(l, 'id'), n=get(l, 'n'), u=get(l, 'u'), src=get(l, 'src'), st=get(l, 'st'), d=d))
ids = {f['id'] for f in F}
MAX = 34  # funds a night: 90 searches and page fetches, up to 15 of them for new funds, and most funds take two
ev = [(D.date.fromisoformat(d), k, i) for d, k, i in re.findall(r"\['(\d{4}-\d\d-\d\d)','(open|close|step)','(\w+)'", s) if i in ids]
def plan(today, ck):
    """Today's list: funds with a date near, then today's group, then any that have waited longest. Never more than MAX."""
    age = lambda f: (today - ck.get(f['id'], D.date(2026, 12, 27))).days
    soon, near = {}, {}
    for d, k, i in sorted(ev):
        n = (d - today).days
        if -7 <= n <= 14 and (i not in near or abs(n) < near[i]): soon[i], near[i] = f'{k} {d}', abs(n)
    due = lambda f: f['id'] in soon and age(f) >= (3 if near[f['id']] <= 3 else 7)
    a = sorted([f for f in F if due(f)], key=lambda f: (near[f['id']], -age(f)))[:MAX]
    b = sorted([f for f in F if f['d'] == today.weekday() and age(f) >= 2 and f not in a], key=lambda f: (-age(f), f['src'] == '1'))[:MAX - len(a)]
    late = sorted([f for f in F if age(f) >= 10 and f not in a + b], key=lambda f: -age(f))[:MAX - len(a) - len(b)]
    return a, b, late, soon
line = lambda f: f"  {f['id']} | {f['n']} | {f['st']} | last checked {ck.get(f['id'], D.date(2026, 12, 27))} | {'funder page' if f['src'] == '1' else 'from another listing'} | {f['u']}"
if __name__ == '__main__':
    a, b, late, soon = plan(today, ck)
    wait = sum((today - ck.get(f['id'], D.date(2026, 12, 27))).days > 21 for f in F)
    print(f"{today:%A %d %B %Y}. {len(F)} funds in all. {len(a + b + late)} to check today. {wait} not checked for over 21 days.")
    print(f"\n1. DATES NEAR ({len(a)})"); [print(line(f) + ' | ' + soon[f['id']]) for f in a]
    print(f"\n2. TODAY'S GROUP, LONGEST WAIT FIRST: {DAYS[today.weekday()]} ({len(b)})"); [print(line(f)) for f in b]
    print(f"\n3. CATCHING UP: OTHER FUNDS THAT HAVE WAITED LONGEST ({len(late)})"); [print(line(f)) for f in late]
    print(f"\n4. REGION TO SEARCH FOR NEW FUNDS: {REG[today.toordinal() % len(REG)]}")
