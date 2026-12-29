#!/usr/bin/env python3
"""Ponawiaj sprawdzenie, dopóki bieżące okno nie ma potwierdzonego wyniku."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path


def slot(now):
    now = now.astimezone(dt.timezone.utc)
    if now.hour < 5:
        return None
    return now.replace(hour=10 if now.hour >= 10 else 5, minute=0, second=0, microsecond=0)


def due(status, now, event='schedule'):
    if event != 'schedule':
        return True
    current = slot(now)
    if current is None:
        return False
    try:
        completed = dt.datetime.fromisoformat(status['completed_at'])
        return not (status['slot'] == current.isoformat() and completed.tzinfo
                    and current <= completed <= now)
    except (KeyError, TypeError, ValueError):
        return True


def evidence(kind, root, today):
    if kind == 'radar':
        path = root/'radar/publikacje.json'
        data = json.loads(path.read_text())
        if data.get('wygenerowano') != today.isoformat() or data.get('do') != today.isoformat():
            raise ValueError('Radar nie ma raportu z bieżącego dnia')
        if not isinstance(data.get('akty'), list):
            raise ValueError('Nieprawidłowa lista publikacji')
        # Plik nowe.json powstaje dopiero w rzeczywistym monitorze, nie przy checkout.
        new = json.loads((root/'radar/nowe.json').read_text())
        if not isinstance(new, list):
            raise ValueError('Nieprawidłowa lista spraw do zgłoszenia')
        result = {'akty': len(data['akty']), 'nowe': len(new), 'do': data['do']}
    else:
        path = root/'wks-slask-wroclaw.ics'
        text = path.read_text().replace('\r\n ', '').replace('\n ', '')
        if not text.startswith('BEGIN:VCALENDAR') or not text.rstrip().endswith('END:VCALENDAR'):
            raise ValueError('Nieprawidłowy plik kalendarza')
        events = text.split('BEGIN:VEVENT')[1:]
        if not events or text.count('END:VEVENT') != len(events):
            raise ValueError('Brak kompletnych meczów w kalendarzu')
        ids = set()
        for block in events:
            fields = dict(line.split(':', 1) for line in block.splitlines() if ':' in line)
            uid = fields['UID']
            if uid in ids:
                raise ValueError('Powtórzony mecz')
            ids.add(uid)
            start = dt.datetime.strptime(fields['DTSTART'], '%Y%m%dT%H%M%SZ')
            end = dt.datetime.strptime(fields['DTEND'], '%Y%m%dT%H%M%SZ')
            if end <= start:
                raise ValueError('Nieprawidłowe godziny meczu')
        result = {'mecze': len(events)}
    result['plik'] = str(path.relative_to(root))
    result['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['due', 'record'])
    parser.add_argument('--kind', choices=['radar', 'wks'], required=True)
    parser.add_argument('--event', default='schedule')
    args = parser.parse_args()
    root = Path('.')
    path = root/('radar/harmonogram-status.json' if args.kind == 'radar' else 'harmonogram-status.json')
    now = dt.datetime.now(dt.timezone.utc)
    if args.command == 'due':
        try:
            status = json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            status = {}
        needed = str(due(status, now, args.event)).lower()
        print('due='+needed)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as handle:
                handle.write('due='+needed+'\n')
    else:
        result = evidence(args.kind, root, now.date())
        current = slot(now)
        status = {'slot': current.isoformat() if current else None,
                  'completed_at': now.isoformat(), 'wynik': result}
        path.write_text(json.dumps(status, ensure_ascii=False, indent=2)+'\n')
        print(json.dumps(status, ensure_ascii=False))
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as handle:
                handle.write('## Sprawdzony wynik\n\n'+json.dumps(status, ensure_ascii=False)+'\n')


if __name__ == '__main__':
    main()
