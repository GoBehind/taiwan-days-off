"""DGPA official days off. Python standard library only; fail before publishing."""
import csv
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
CATALOG = 'https://data.gov.tw/api/v2/rest/dataset/14718'
EXPECTED = {2025: 118, 2026: 120, 2027: 121}
WEEKDAYS = '一二三四五六日'

def fetch(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {'data.gov.tw', 'www.dgpa.gov.tw'}:
        raise ValueError('Untrusted official source URL')
    url = urllib.parse.quote(url, safe=':/?&=%')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8.7.1", "Accept": "application/json,text/csv,*/*"}), timeout=60) as response:
                if urllib.parse.urlsplit(response.url).hostname not in {'data.gov.tw', 'www.dgpa.gov.tw'}:
                    raise ValueError('Unexpected redirect')
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def discover(payload):
    result = payload['result']
    if not payload['success'] or result['datasetId'] != 14718 or result['publisherOID'] != '2.16.886.101.20003.20072':
        raise ValueError('Wrong official dataset')
    sources = {}
    # Later entries are revised releases in this official catalogue.
    for item in result['distribution']:
        name = item['resourceDescription']
        m = re.match(r'^(\d{3})年中華民國政府行政機關辦公日曆表', name)
        if m and 'Google' not in name and item['resourceFormat'].upper() == 'CSV':
            year = int(m[1]) + 1911
            if year >= 2025:
                sources[year] = {'url': item['resourceDownloadUrl'], 'title': name}
    if not {2025, 2026, 2027} <= sources.keys():
        raise ValueError('Catalogue lost baseline years')
    return sources

def parse(raw, year):
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        content = raw.decode('cp950')
    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames != ['西元日期', '星期', '是否放假', '備註']:
        raise ValueError('Unexpected CSV schema')
    days = {}
    for row in reader:
        date = dt.datetime.strptime(row['西元日期'], '%Y%m%d').date()
        flag = row['是否放假']
        if date.year != year or date in days or flag not in {'0', '2'} or row['星期'] != WEEKDAYS[date.weekday()]:
            raise ValueError('Duplicate, invalid flag/year/weekday')
        days[date] = {'off': flag == '2', 'note': row['備註'].strip()}
    first = dt.date(year, 1, 1)
    length = (dt.date(year + 1, 1, 1) - first).days
    if set(days) != {first + dt.timedelta(days=i) for i in range(length)}:
        raise ValueError('Incomplete year')
    count = sum(d['off'] for d in days.values())
    if not 100 <= count <= 135 or (year in EXPECTED and count != EXPECTED[year]):
        raise ValueError(f'{year}: unexpected holiday total {count}')
    return days

def escape(s):
    return s.replace('\\', '\\\\').replace('\n', '\\n').replace(';', '\\;').replace(',', '\\,').replace('\r', '')

def fold(line):
    lines, chunk = [], ''
    for char in line:
        if len((chunk + char).encode()) > 75:
            lines.append(chunk)
            chunk = ' '
        chunk += char
    return '\r\n'.join(lines + [chunk])

def render(days, stamp):
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//GoBehind//Taiwan Days Off//ZH-TW', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:台灣休假日', 'X-WR-TIMEZONE:Asia/Taipei', 'REFRESH-INTERVAL;VALUE=DURATION:PT12H', 'X-PUBLISHED-TTL:PT12H']
    for date, info in sorted(days.items()):
        if not info['off']:
            continue
        name = info['note'] or ('週六休假' if date.weekday() == 5 else '週日休假' if date.weekday() == 6 else '休假日')
        lines += ['BEGIN:VEVENT', f'UID:tw-day-off-{date:%Y%m%d}@gobehind.github.io', f'DTSTAMP:{stamp}', f'LAST-MODIFIED:{stamp}', f'DTSTART;VALUE=DATE:{date:%Y%m%d}', f'DTEND;VALUE=DATE:{date + dt.timedelta(days=1):%Y%m%d}', 'SUMMARY:' + escape(name), 'DESCRIPTION:' + escape('依行政院人事行政總處政府行政機關辦公日曆表。' + info['note']), 'TRANSP:TRANSPARENT', 'STATUS:CONFIRMED', 'X-APPLE-DEFAULT-ALARM:FALSE', 'END:VEVENT']
    return ('\r\n'.join(map(fold, lines + ['END:VCALENDAR'])) + '\r\n').encode()

def build(root=ROOT, offline=False, current_year=None):
    old_path = root / 'data/sources.json'
    old = json.loads(old_path.read_text()) if old_path.exists() else {}
    sources = {int(k): v for k, v in old.items()} if offline else discover(json.loads(fetch(CATALOG)))
    if set(map(int, old)) - sources.keys():
        raise ValueError('Catalogue lost a previously published year')
    all_days, raw_files, report = {}, {}, {}
    for year, source in sorted(sources.items()):
        raw = (root / f'data/{year}.csv').read_bytes() if offline else fetch(source['url'])
        days = parse(raw, year)
        all_days.update(days)
        raw_files[f'{year}.csv'] = raw
        report[str(year)] = {'days': len(days), 'days_off': sum(x['off'] for x in days.values()), 'working_weekends': [str(d) for d, x in sorted(days.items()) if d.weekday() >= 5 and not x['off']], 'sha256': hashlib.sha256(raw).hexdigest(), **source}
    today = current_year or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).year
    if today not in sources:
        raise ValueError('Current year not officially available; retaining published feed')
    # Stamp changes only when event data changes, keeping unchanged refreshes stable.
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    previous = root / 'public/taiwan-days-off.ics'
    if previous.exists():
        old_stamp = re.search(rb'DTSTAMP:(\d{8}T\d{6}Z)', previous.read_bytes())
        if old_stamp and render(all_days, old_stamp[1].decode()) == previous.read_bytes():
            stamp = old_stamp[1].decode()
    feed = render(all_days, stamp)
    # All network and validation has completed. CI publishes only after all checks pass.
    for directory in ('data', 'public'):
        (root / directory).mkdir(exist_ok=True)
    for name, raw in raw_files.items():
        (root / 'data' / name).write_bytes(raw)
    old_path.write_text(json.dumps(sources, ensure_ascii=False, indent=2) + '\n')
    for path, data in [('public/taiwan-days-off.ics', feed), ('public/status.json', (json.dumps({'years': report, 'last_content_change_utc': stamp}, ensure_ascii=False, indent=2) + '\n').encode())]:
        temporary = root / (path + '.tmp')
        temporary.write_bytes(data)
        os.replace(temporary, root / path)
    print(json.dumps({y: r['days_off'] for y, r in report.items()}))

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true')
    build(offline=parser.parse_args().offline)
