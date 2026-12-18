"""Restore only dates/schema_version from a migration backup, never overwrite newer business data."""
import argparse
import json
import sys
from pathlib import Path
from bson import json_util
from pymongo import MongoClient
from pymongo.errors import PyMongoError
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings
from app.services.order_dates import date_migration_plan


def restore(db, documents, *, apply=False):
    report = {'mode': 'apply' if apply else 'dry-run', 'planned': 0, 'restored': 0, 'conflicts': []}
    for original in documents:
        plan = date_migration_plan(original)
        if plan is None:
            continue
        current = db.orders.find_one({'_id': original['_id']})
        # Exact Extended JSON comparison preserves integer/date/BSON distinctions.
        normalized = original | plan
        if current is None or json_util.dumps(current, sort_keys=True) != json_util.dumps(normalized, sort_keys=True):
            if current == original: continue  # already restored
            report['conflicts'].append(str(original['_id']))
            continue
        report['planned'] += 1
        if apply:
            change = {'$set': {'dates': original['dates']}}
            if 'schema_version' in original: change['$set']['schema_version'] = original['schema_version']
            else: change['$unset'] = {'schema_version': ''}
            result = db.orders.update_one(current, change)
            if result.matched_count: report['restored'] += 1
            else: report['conflicts'].append(str(original['_id']))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--maintenance-ack', action='store_true')
    args = parser.parse_args()
    if args.apply and not args.maintenance_ack:
        parser.error('--apply requires --maintenance-ack')
    try:
        documents = [json_util.loads(line) for line in args.backup.read_text(encoding='utf-8').splitlines() if line.strip()]
        with MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000) as client:
            report = restore(client[settings.DB_NAME], documents, apply=args.apply)
            print(json.dumps(report, indent=2))
            return 1 if report['conflicts'] else 0
    except (PyMongoError, ValueError, OSError):
        print('Restore unavailable. Check backup and database; no business fields are overwritten.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
