import copy
import datetime as dt
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import calendar_service as service

class CalendarTests(unittest.TestCase):
    def test_official_totals_and_dates(self):
        parsed = {}
        for year, count in service.EXPECTED.items():
            days = service.parse((service.ROOT / f'data/{year}.csv').read_bytes(), year)
            self.assertEqual(sum(x['off'] for x in days.values()), count)
            parsed[year] = days
        self.assertFalse(parsed[2025][dt.date(2025, 2, 8)]['off'])  # Saturday make-up work
        self.assertTrue(parsed[2026][dt.date(2026, 2, 20)]['off'])
        self.assertTrue(parsed[2027][dt.date(2027, 12, 31)]['off'])  # next year's New Year substitute
        self.assertFalse(parsed[2027][dt.date(2027, 11, 30)]['off'])

    def test_ics_semantics(self):
        days = {}
        for year in service.EXPECTED:
            days.update(service.parse((service.ROOT / f'data/{year}.csv').read_bytes(), year))
        data = service.render(days, '20261202T000000Z')
        text = data.decode().replace('\r\n ', '')
        self.assertEqual(text.count('BEGIN:VEVENT'), 359)
        self.assertNotIn('VALARM', text)
        self.assertNotIn('DTSTART;VALUE=DATE:20250208', text)
        dates, uids = [], []
        for block in text.split('BEGIN:VEVENT\r\n')[1:]:
            fields = dict(line.split(':', 1) for line in block.split('END:VEVENT')[0].strip().split('\r\n'))
            date = dt.datetime.strptime(fields['DTSTART;VALUE=DATE'], '%Y%m%d').date()
            self.assertEqual(fields['DTEND;VALUE=DATE'], (date + dt.timedelta(days=1)).strftime('%Y%m%d'))
            self.assertEqual(fields['UID'], f'tw-day-off-{date:%Y%m%d}@gobehind.github.io')
            dates.append(date)
            uids.append(fields['UID'])
        self.assertEqual(len(dates), len(set(dates)))
        self.assertEqual(len(uids), len(set(uids)))
        self.assertTrue(all(len(line) <= 75 for line in data.split(b'\r\n')))
        self.assertEqual(service.render(days, '20261202T000000Z'), data)

    def test_rejects_bad_data(self):
        raw = (service.ROOT / 'data/2026.csv').read_bytes()
        for bad in [raw[:400], raw + raw.splitlines(keepends=True)[1], raw.replace(b',2,', b',1,', 1), raw.replace(b'20260101', b'20270101', 1)]:
            with self.assertRaises(ValueError):
                service.parse(bad, 2026)

    def test_failure_preserves_published_files(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            shutil.copytree(service.ROOT / 'data', root / 'data')
            shutil.copytree(service.ROOT / 'public', root / 'public')
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            sources = json.loads((root / 'data/sources.json').read_text())
            with patch.object(service, 'discover', return_value={int(k):v for k,v in sources.items()}), patch.object(service, 'fetch', side_effect=[b'{}', (root/'data/2025.csv').read_bytes(), b'truncated']):
                with self.assertRaises(ValueError):
                    service.build(root, current_year=2026)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            with patch.object(service, 'fetch', side_effect=OSError('network down')):
                with self.assertRaises(OSError):
                    service.build(root, current_year=2026)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            service.build(root, offline=True, current_year=2026)
            self.assertEqual((root/'public/taiwan-days-off.ics').read_bytes(), before[Path('public/taiwan-days-off.ics')])

    def test_future_year_discovery_and_leap_day(self):
        resources = []
        for year in [2025, 2026, 2027, 2028]:
            resources.append({'resourceDescription': f'{year-1911}年中華民國政府行政機關辦公日曆表', 'resourceFormat':'CSV', 'resourceDownloadUrl':'https://www.dgpa.gov.tw/future.csv'})
        payload = {'success':True, 'result':{'datasetId':14718, 'publisherOID':'2.16.886.101.20003.20072', 'distribution':resources}}
        self.assertIn(2028, service.discover(payload))
        rows = ['西元日期,星期,是否放假,備註']
        for i in range(366):
            date = dt.date(2028,1,1)+dt.timedelta(days=i)
            rows.append(f'{date:%Y%m%d},{service.WEEKDAYS[date.weekday()]},{2 if date.weekday()>=5 else 0},')
        parsed = service.parse(('\n'.join(rows)).encode(),2028)
        self.assertIn(dt.date(2028,2,29),parsed)
        with self.assertRaises(ValueError):
            service.parse(('\n'.join(rows[:-1])).encode(),2028)

if __name__ == '__main__':
    unittest.main()
