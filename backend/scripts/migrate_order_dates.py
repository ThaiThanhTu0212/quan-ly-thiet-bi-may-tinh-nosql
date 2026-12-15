"""Dry-run by default; backed-up, compare-and-set conversion of legacy order dates."""
import argparse
import json
import sys
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from bson import json_util
from pymongo import MongoClient
from pymongo.errors import PyMongoError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings
from app.services.order_dates import date_migration_plan


def business_fingerprint(documents):
    normalized = [{k: v for k, v in doc.items() if k not in ('dates', 'schema_version')}
                  for doc in sorted(documents, key=lambda d: str(d['_id']))]
    return hashlib.sha256(json_util.dumps(normalized, sort_keys=True,
                           json_options=json_util.CANONICAL_JSON_OPTIONS).encode()).hexdigest()


def audit_documents(documents):
    plans, invalid = [], []
    for doc in documents:
        try:
            change = date_migration_plan(doc)
            if change:
                plans.append((doc, change))
        except (ValueError, TypeError, OverflowError) as error:
            invalid.append({'id': str(doc['_id']), 'issue': str(error)})
    return plans, invalid


def migrate(db, *, apply=False, backup=None):
    docs = list(db.orders.find({}))
    plans, invalid = audit_documents(docs)
    report = {'mode': 'apply' if apply else 'dry-run', 'scanned': len(docs), 'planned': len(plans),
              'invalid': invalid, 'updated': 0, 'conflicts': [], 'business_fingerprint_before': business_fingerprint(docs)}
    if not apply or invalid:
        return report
    if backup is None:
        raise ValueError('Backup path is required for apply')
    # Exclusive creation prevents overwriting an earlier backup; Extended JSON preserves BSON types.
    backup = Path(backup)
    backup.parent.mkdir(parents=True, exist_ok=True)
    with backup.open('x', encoding='utf-8') as stream:
        for doc in docs:
            stream.write(json_util.dumps(doc, json_options=json_util.CANONICAL_JSON_OPTIONS) + '\n')
        stream.flush()
        import os
        os.fsync(stream.fileno())
    for doc, change in plans:
        condition = {'_id': doc['_id'], 'dates': doc['dates'], 'schema_version':
                     doc['schema_version'] if 'schema_version' in doc else {'$exists': False}}
        result = db.orders.update_one(condition, {'$set': change})
        if result.matched_count != 1:
            report['conflicts'].append(str(doc['_id']))
        else:
            report['updated'] += 1
    verified = list(db.orders.find({}))
    report['verified_count'] = len(verified)
    report['business_fingerprint_after'] = business_fingerprint(verified)
    report['business_unchanged'] = report['business_fingerprint_before'] == report['business_fingerprint_after']
    remaining, invalid = audit_documents(verified)
    report['remaining_legacy'] = len(remaining)
    report['invalid_after'] = invalid
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--maintenance-ack', action='store_true', help='Confirm application writes are stopped')
    parser.add_argument('--backup', type=Path, help='New local JSONL backup file; required with --apply')
    args = parser.parse_args()
    if args.apply and (not args.maintenance_ack or not args.backup):
        parser.error('--apply requires --maintenance-ack and --backup (stop writes and use a database copy first)')
    try:
        with MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000) as client:
            client.admin.command('ping')
            report = migrate(client[settings.DB_NAME], apply=args.apply, backup=args.backup)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1 if (report['invalid'] or report['conflicts'] or report.get('invalid_after') or
                         report.get('remaining_legacy') or report.get('business_unchanged') is False) else 0
    except (PyMongoError, ValueError, OSError) as error:
        # Do not print raw connection errors, which may contain credentials/hosts.
        print('Migration failed: ' + type(error).__name__, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
