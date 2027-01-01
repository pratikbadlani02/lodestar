"""Create an importable all-day reminder from the database provider's expiry date."""
import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expiry', type=date.fromisoformat, help='Confirmed expiry date (YYYY-MM-DD)')
    parser.add_argument('--output', type=Path, default=Path('lodestar-database-expiry.ics'))
    args = parser.parse_args()
    if args.expiry <= date.today() or args.expiry == date.max:
        parser.error('Enter a future database expiry date.')
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Lodestar//Database renewal//EN',
        'BEGIN:VEVENT', f'UID:lodestar-postgres-{args.expiry:%Y%m%d}@localhost',
        f'DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}',
        f'DTSTART;VALUE=DATE:{args.expiry:%Y%m%d}',
        f'DTEND;VALUE=DATE:{args.expiry + timedelta(days=1):%Y%m%d}',
        'SUMMARY:Lodestar PostgreSQL expiration',
        'DESCRIPTION:Verify an off-site restore and renew or migrate the database.',
    ]
    for days in (14, 7, 1):
        lines.extend(['BEGIN:VALARM', 'ACTION:DISPLAY', f'TRIGGER:-P{days}D',
                      'DESCRIPTION:Check Lodestar database renewal and recovery.', 'END:VALARM'])
    lines.extend(['END:VEVENT', 'END:VCALENDAR'])
    try:
        with args.output.open('x', encoding='utf-8', newline='\r\n') as calendar:
            calendar.write('\n'.join(lines) + '\n')
    except FileExistsError:
        parser.error('Calendar file already exists. Choose a different --output path.')
    print(f'Import {args.output} into your calendar and verify the reminders.')


if __name__ == '__main__':
    main()