"""Serve the dashboard and keep its data as CSV files laid out exactly like the workbook's sheets.
Run: python3 server.py, then open http://localhost:8000"""
import base64
import csv
import io
import json
import os
from datetime import date, timedelta
from functools import partial
from hmac import compare_digest, digest
from http.cookies import SimpleCookie
from http.server import HTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
AS_OF = '2026-12-02'  # the data is up to date through this day
DEMO_PASSWORD = os.environ.get('DEMO_PASSWORD')
REVIEW_CREDENTIALS = base64.b64encode(f'reviewer:{DEMO_PASSWORD}'.encode()) if DEMO_PASSWORD else None
REVIEW_LINK_TOKEN = digest(DEMO_PASSWORD.encode(), b'review-link', 'sha256').hex() if DEMO_PASSWORD else ''
REVIEW_COOKIE_TOKEN = digest(DEMO_PASSWORD.encode(), b'review-session', 'sha256').hex() if DEMO_PASSWORD else ''
REVIEW_COOKIE_NAME = 'review_session'

# One CSV file per sheet: line 1 the sheet's title, line 2 its column names, then its rows, newest first.
BRAND = [('Brand', 'name'), ('Vertical', 'vertical'), ('Market', 'market'), ('Live since', 'live'),
         ('Target CPA (new customer)', 'target'), ('Management fee', 'feeP'), ('Account manager', 'am'),
         ('Brand contact', 'contact'), ('Payment terms', 'terms'), ('Internal notes', 'notes')]
RESULTS = [('Total Spend', 'spend'), ('Impressions', 'impr'), ('Link Clicks', 'clicks'),
           ('Meta Purchases', 'metaP'), ('Orders', 'orders'), ('New Customers', 'newC'), ('Revenue', 'rev')]
KEYS = [f for _, f in RESULTS]
DAILY = ['Date', 'Campaign', 'Spend'] + [c for c, _ in RESULTS[1:]]
WEEK = ['Year', 'Week #', 'Start Date', 'End Date', 'Top-up received', 'Brand Balance', 'Total Spend', 'Impressions',
        'Link Clicks', 'CPM', 'CTR', 'Meta Purchases', 'Orders', 'New Customers', 'Revenue', 'CPA (all orders)',
        'CPA (new customers)', 'AOV', 'Management fee', 'Our costs', 'Our profit', 'Internal comment']
BRAND_WEEK = WEEK[:WEEK.index('Management fee') + 1]  # the brand's sheet stops before our costs
RATIOS = [('CPM', 'spend', 'impr', 1000), ('CTR', 'clicks', 'impr', 1), ('CPA (all orders)', 'spend', 'orders', 1),
          ('CPA (new customers)', 'spend', 'newC', 1), ('AOV', 'rev', 'orders', 1)]


def short(b):
    # ponytail: sheets are named by the brand's first word, as in the workbook; two brands sharing one would clash
    return b['name'].split()[0]


def cell(where, row, col, kind='num'):
    # ponytail: plain numbers and YYYY-MM-DD dates only; a cell Excel rewrote as 30/11/2026 or $1,234 is refused, not guessed
    v = (row.get(col) or '').strip()
    try:
        if kind == 'text':
            return v
        if kind == 'date':
            date.fromisoformat(v)
            return v
        if not v and kind in ('num0', 'opt'):  # a blank top-up = no payment that week; any other blank stays missing, never 0 (Rule 5)
            return 0 if kind == 'num0' else None
        return int(v) if v.lstrip('-').isdigit() else float(v)
    except ValueError:
        raise ValueError(f"{where}: {col} is '{v}', expected "
                         + ('a date written YYYY-MM-DD' if kind == 'date' else 'a plain number')) from None


def sheet(name):
    with open(os.path.join(DATA, name), newline='', encoding='utf-8-sig') as f:
        lines = csv.reader(f)
        next(lines, None)  # the title
        cols = next(lines, [])
        for n, row in enumerate(lines, 3):
            if row and row[0] == 'TOTAL':
                return
            if any(c.strip() for c in row):
                yield f'{name} line {n}', dict(zip(cols, row))


def load():
    """The sheets -> the dashboard's data. Only typed columns are read; the calculated ones are rewritten on every save."""
    brands = []
    for where, r in sheet('Brands.csv'):
        b = {f: cell(where, r, c, 'date' if f == 'live' else 'num' if f in ('target', 'feeP') else 'text') for c, f in BRAND}
        brands.append({**b, 'daily_performance': {'campaigns': [], 'rows': []}, 'weekly_manual': {}, 'weekly_inputs': {}})
    for b in brands:
        d = b['daily_performance']
        if os.path.exists(os.path.join(DATA, f'Daily - {short(b)}.csv')):
            for where, r in reversed(list(sheet(f'Daily - {short(b)}.csv'))):  # oldest first keeps the campaigns in order
                c = cell(where, r, 'Campaign', 'text')
                if c not in d['campaigns']:
                    d['campaigns'].append(c)
                d['rows'].append([cell(where, r, 'Date', 'date'), d['campaigns'].index(c), cell(where, r, 'Spend')]
                                 + [cell(where, r, col, 'opt') for col in DAILY[3:]])
        for where, r in sheet(f'INT - {short(b)} weekly.csv'):
            s = cell(where, r, 'Start Date', 'date')
            b['weekly_inputs'][s] = {'top': cell(where, r, 'Top-up received', 'num0'), 'costs': cell(where, r, 'Our costs', 'opt'),
                                     'comment': cell(where, r, 'Internal comment', 'text'),
                                     # Week # is calculated, but "(revised)" in it marks a week corrected after the brand saw it
                                     'revised': 'revised' in cell(where, r, 'Week #', 'text')}
            if any((r.get(c) or '').strip() for c, _ in RESULTS):  # any result typed = a weekly report (ignored when the week has daily rows)
                b['weekly_manual'][s] = {f: cell(where, r, c, 'opt') for c, f in RESULTS}
    return {'asOf': AS_OF, 'brands': brands}


def weeks(b):
    """Each week's numbers by the rules in "what you found in the data": its daily rows whenever it has any (Rule 1),
    else its typed weekly report (Rule 2). Same rule as weeks() in dashboard/index.html."""
    rows, man = b['daily_performance']['rows'], b['weekly_manual']
    end = date.fromisoformat(max([AS_OF] + [r[0] for r in rows]))
    daily = {}
    for r in rows:
        day = date.fromisoformat(r[0])
        d = daily.setdefault((day - timedelta(day.weekday())).isoformat(), {'n': set(), **dict.fromkeys(KEYS, 0)})
        d['n'].add(r[0])
        for k, v in zip(KEYS, r[2:]):
            d[k] = None if d[k] is None or v is None else d[k] + v  # one missing day leaves the week's total missing
    out, bal = [], 0
    for s in sorted({*man, *daily, *b['weekly_inputs']}):  # a week with only a top-up, costs or comment is kept too
        exp = max(0, min(7, (end - date.fromisoformat(s)).days + 1))
        d = daily.get(s)
        src = ('daily' if len(d['n']) >= exp else 'partial') if d else 'weekly' if s in man else 'none'
        v = d or man.get(s, {})  # 'none': no results yet, so every result is missing (Rule 5)
        i = b['weekly_inputs'].get(s, {})
        w = {'start': s, 'src': src, 'exp': exp, 'days': (exp or 7) if src == 'weekly' else len(d['n']) if d else 0,
             'top': i.get('top', 0), 'costs': i.get('costs'), 'comment': i.get('comment', ''), 'revised': i.get('revised', False),
             **{k: v.get(k) for k in KEYS}}
        w['fee'] = None if w['spend'] is None else w['spend'] * b['feeP']
        w['profit'] = None if w['costs'] is None or w['fee'] is None else w['fee'] - w['costs']
        bal += w['top'] - (w['spend'] or 0) - (w['fee'] or 0)  # a week without results yet still counts its top-up
        w['bal'] = bal
        out.append(w)
    return out


def rnd(x, d=2):
    x = round(x, d)
    return int(x) if x == int(x) else x  # -4477, not -4477.0, as the workbook shows it


AMOUNTS = RESULTS + [('Management fee', 'fee'), ('Our costs', 'costs'), ('Our profit', 'profit')]


def week_row(w):
    s = date.fromisoformat(w['start'])
    tags = ['revised'] if w['revised'] else []
    if w['src'] == 'none':
        tags.append('no results yet')
    elif w['days'] < 7:  # the current week, or a past week with days missing
        tags.append(('week to date, ' if w['exp'] < 7 else '') + f"{w['days']} of 7 days")
    v = {'Year': s.isocalendar()[0], 'Week #': f"Week {s.isocalendar()[1]}" + (f" ({', '.join(tags)})" if tags else ''),
         'Start Date': w['start'], 'End Date': (s + timedelta(6)).isoformat(), 'Top-up received': w['top'] or '',
         'Brand Balance': rnd(w['bal']), 'Internal comment': w['comment'],
         **{c: rnd(w[f]) for c, f in AMOUNTS if w[f] is not None},  # missing stays blank (Rule 5)
         **{c: rnd(w[a] / w[d] * k, 4) for c, a, d, k in RATIOS if w[a] is not None and w[d]}}  # so does dividing by 0
    return [v.get(c, '') for c in WEEK]


def total_row(W):
    """TOTAL: amounts are the sum of the rows as shown, ratios are total ÷ total (Rule 3), both leaving out missing weeks."""
    v = {'Year': 'TOTAL', 'Top-up received': sum(w['top'] for w in W)}
    for c, f in AMOUNTS:
        xs = [round(w[f], 2) for w in W if w[f] is not None]
        v[c] = rnd(sum(xs)) if xs else ''  # a column missing in every week stays blank, not 0
    for c, a, d, k in RATIOS:
        ws = [w for w in W if w[a] is not None and w[d] is not None]
        den = sum(w[d] for w in ws)
        v[c] = rnd(sum(w[a] for w in ws) / den * k, 4) if den else ''
    return [v.get(c, '') for c in WEEK]


def save(data):
    """The dashboard's data -> every sheet. Every file is built before any is written."""
    out = {}

    def table(name, title, cols, rs):
        f = io.StringIO()
        w = csv.writer(f, lineterminator='\n')
        w.writerows([[title] + [''] * (len(cols) - 1), cols] + rs)
        out[name] = f.getvalue()

    bs = data['brands']
    table('Brands.csv', 'Meta sponsored brands - account list (internal)', [c for c, _ in BRAND], [[b[f] for _, f in BRAND] for b in bs])
    for b in bs:
        W = weeks(b)
        rs = [week_row(w) for w in reversed(W)] + [total_row(W)]
        table(f'INT - {short(b)} weekly.csv', f"{b['name']} Spons Weekly Report (internal)", WEEK, rs)
        table(f'BRAND - {short(b)} weekly.csv', f"{b['name']} - Meta Ads Weekly Report", BRAND_WEEK, [r[:len(BRAND_WEEK)] for r in rs])
        d = b['daily_performance']
        if d['rows']:
            table(f'Daily - {short(b)}.csv', f"{b['name']} - daily by campaign", DAILY,
                  [[r[0], d['campaigns'][r[1]]] + r[2:] for r in sorted(d['rows'], key=lambda r: (r[0], r[1]), reverse=True)])
    for name, text in out.items():
        tmp = os.path.join(DATA, name + '.tmp')
        with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:  # BOM: Excel then reads the file as UTF-8
            f.write(text)
        os.replace(tmp, os.path.join(DATA, name))  # a crash mid-write never leaves a half-written file


class Handler(SimpleHTTPRequestHandler):
    # Browsers can read files but never write them to disk, so saves come here. Everything else is dashboard/ as static files.
    def end_headers(self):
        if REVIEW_CREDENTIALS:
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def reviewer_authenticated(self):
        if not REVIEW_CREDENTIALS:
            return True
        session = SimpleCookie(self.headers.get('Cookie', '')).get(REVIEW_COOKIE_NAME)
        if session and compare_digest(session.value.encode(), REVIEW_COOKIE_TOKEN.encode()):
            return True
        scheme, _, credentials = self.headers.get('Authorization', '').partition(' ')
        if scheme.lower() == 'basic' and compare_digest(credentials.strip().encode('latin-1'), REVIEW_CREDENTIALS):
            return True
        self.send_response(401)
        self.send_header('WWW-Authenticate', 'Basic realm="Home assignment demo", charset="UTF-8"')
        self.send_header('Content-Length', '0')
        self.end_headers()
        return False

    def reply(self, code, body='', ctype='text/plain; charset=utf-8'):
        body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health':
            return self.reply(200, 'ok')
        if self.path == '/review':
            self.path = '/review.html'
            return super().do_GET()
        if not self.reviewer_authenticated():
            return
        if self.path != '/api/reports':
            return super().do_GET()
        try:
            self.reply(200, json.dumps(load()), 'application/json')
        except (OSError, ValueError) as e:
            self.reply(500, str(e))

    def do_HEAD(self):
        if self.path == '/review':
            self.path = '/review.html'
            return super().do_HEAD()
        if self.reviewer_authenticated():
            super().do_HEAD()

    def do_POST(self):
        if self.path != '/review' or not REVIEW_LINK_TOKEN:
            return self.reply(404, 'Not found')
        token = REVIEW_LINK_TOKEN.encode()
        if (self.headers.get('Content-Type') != 'application/octet-stream'
                or self.headers.get('Content-Length') != str(len(token))
                or not compare_digest(self.rfile.read(len(token)), token)):
            return self.reply(403, 'Invalid review link')
        self.send_response(204)
        self.send_header('Set-Cookie', f'{REVIEW_COOKIE_NAME}={REVIEW_COOKIE_TOKEN}; Path=/; Secure; HttpOnly; SameSite=Lax')
        self.end_headers()

    def do_PUT(self):
        if not self.reviewer_authenticated():
            return
        if self.path != '/api/reports':
            return self.reply(404, 'Not found')
        try:
            save(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        except (TypeError, ValueError, KeyError, IndexError, AttributeError) as e:
            return self.reply(400, f'the data was not in the expected shape ({e!r})')
        self.reply(204)


if __name__ == '__main__':
    # ponytail: single-threaded server and last save wins; add per-row writes if several people edit at once
    hosted_port = os.environ.get('PORT')
    if hosted_port and not REVIEW_CREDENTIALS:
        raise SystemExit('Set DEMO_PASSWORD before starting the hosted demo.')
    host = '0.0.0.0' if hosted_port else '127.0.0.1'
    port = int(hosted_port) if hosted_port else 8000
    print(f'Dashboard listening on {host}:{port}', flush=True)
    HTTPServer((host, port), partial(Handler, directory=os.path.join(HERE, 'dashboard'))).serve_forever()
