"""UTC normalization with no guessed timezone for legacy text values."""
from datetime import datetime, timezone

DATE_FIELDS = ('created_at', 'paid_at', 'estimated_delivery', 'cancelled_at')


def parse_order_date(value):
    if isinstance(value, datetime):
        # PyMongo's default decoder returns naive UTC for BSON Date.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Expected BSON Date or ISO datetime with timezone')
    date = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError('Legacy text date has no timezone; manual review required')
    return date.astimezone(timezone.utc)


def date_migration_plan(document):
    dates = document.get('dates')
    if not isinstance(dates, dict):
        raise ValueError('dates is missing or is not an object')
    if dates.get('created_at') is None:
        raise ValueError('dates.created_at is required')
    converted = dict(dates)
    changed = False
    for key in DATE_FIELDS:
        if key not in dates or dates[key] is None:
            continue
        try:
            converted[key] = parse_order_date(dates[key])
        except (ValueError, TypeError, OverflowError) as error:
            raise ValueError(f'dates.{key}: {error}') from None
        changed |= isinstance(dates[key], str)
    return {'dates': converted, 'schema_version': 2} if changed or document.get('schema_version') != 2 else None
