import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from harmonogram import due, evidence


class ScheduleTests(unittest.TestCase):
    now = dt.datetime.fromisoformat('2026-12-29T08:30:00+00:00')

    def test_missing_success_retries_even_after_late_trigger(self):
        self.assertTrue(due({}, self.now))
        self.assertFalse(due({}, self.now.replace(hour=4)))

    def test_success_skips_only_current_window(self):
        status = {'slot':'2026-12-29T05:00:00+00:00', 'completed_at':'2026-12-29T08:10:00+00:00'}
        self.assertFalse(due(status, self.now))
        self.assertTrue(due(status, self.now.replace(hour=10)))
        self.assertTrue(due(status, self.now+dt.timedelta(days=1)))
        self.assertTrue(due(status, self.now, 'workflow_dispatch'))
        self.assertTrue(due(status, self.now, 'push'))

    def test_invalid_or_future_status_cannot_skip(self):
        for status in (None, [], {}, {'slot':'bad'},
                       {'slot':'2026-12-29T05:00:00+00:00','completed_at':'2026-12-30T08:00:00+00:00'},
                       {'slot':'2026-12-29T05:00:00+00:00','completed_at':'2026-12-29T08:00:00'}):
            self.assertTrue(due(status, self.now))

    def test_utc_slots_stay_correct_across_polish_summer_time(self):
        from zoneinfo import ZoneInfo
        for date,hour in [('2026-12-29',6),('2026-06-29',7)]:
            now=dt.datetime.fromisoformat(date+'T05:20:00+00:00')
            self.assertEqual(now.astimezone(ZoneInfo('Europe/Warsaw')).hour,hour)
            self.assertTrue(due({},now))


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'radar').mkdir()
        self.today=dt.date(2026,12,29)

    def radar(self,date):
        (self.root/'radar/publikacje.json').write_text(json.dumps({'wygenerowano':date,'do':date,'akty':[]}))
        (self.root/'radar/nowe.json').write_text('[]')

    def calendar(self,extra=''):
        event='BEGIN:VEVENT\nUID:12345@plk\nDTSTART:20270102T163000Z\nDTEND:20270102T183000Z\nEND:VEVENT\n'
        (self.root/'wks-slask-wroclaw.ics').write_text('BEGIN:VCALENDAR\n'+event+extra+'END:VCALENDAR\n')
        return event

    def test_empty_but_fresh_radar_is_valid_stale_is_not(self):
        self.radar('2026-12-29')
        self.assertEqual(evidence('radar',self.root,self.today)['akty'],0)
        self.radar('2026-12-28')
        with self.assertRaises(ValueError):evidence('radar',self.root,self.today)

    def test_missing_monitor_output_is_not_success(self):
        self.radar('2026-12-29');(self.root/'radar/nowe.json').unlink()
        with self.assertRaises(FileNotFoundError):evidence('radar',self.root,self.today)

    def test_calendar_has_unique_complete_valid_events(self):
        event=self.calendar()
        self.assertEqual(evidence('wks',self.root,self.today)['mecze'],1)
        self.calendar(event)
        with self.assertRaisesRegex(ValueError,'Powtórzony'):evidence('wks',self.root,self.today)
        self.calendar('BEGIN:VEVENT\n')
        with self.assertRaises(ValueError):evidence('wks',self.root,self.today)
        (self.root/'wks-slask-wroclaw.ics').write_text('BEGIN:VCALENDAR\nEND:VCALENDAR\n')
        with self.assertRaises(ValueError):evidence('wks',self.root,self.today)

    def test_calendar_invalid_time_rejected(self):
        self.calendar();p=self.root/'wks-slask-wroclaw.ics'
        p.write_text(p.read_text().replace('20270102T183000Z','20270102T153000Z'))
        with self.assertRaises(ValueError):evidence('wks',self.root,self.today)


if __name__ == '__main__':unittest.main()
