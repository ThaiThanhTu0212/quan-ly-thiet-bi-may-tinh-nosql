"""Measure the inventory history API pipeline on a disposable local database."""
import argparse
from datetime import datetime, timedelta, timezone
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from benchmark_indexes import Scenario, explain, insert_batches, local_uri, pretty, winning_indexes
from app.services.inventory import movement_history_pipeline


def movement_rows(count: int, start: datetime):
    for index in range(count):
        yield {
            'movement_id': f'BENCH-{index:08}', 'sku': f'BENCH-{index % 40:02}',
            'created_at': start + timedelta(minutes=index // 2),
            'movement_type': 'receipt', 'quantity_delta': 1,
        }


def measure_history(db, scenario, repeats):
    pipeline = scenario.command['pipeline']
    expected = next(db.inventory_movements.aggregate(pipeline))
    timings = []
    stats = []
    indexes = set()
    for _ in range(repeats):
        start = perf_counter_ns()
        actual = next(db.inventory_movements.aggregate(pipeline))
        timings.append((perf_counter_ns() - start) / 1_000_000)
        if actual != expected:
            raise RuntimeError('Kết quả lịch sử thay đổi trong lúc đo.')
        metrics, details = explain(db, scenario, None)
        stats.append(metrics)
        indexes.update(winning_indexes(details['winningPlan']))
    return expected, {
        'median_wall_ms': round(median(timings), 3),
        'median_docs_examined': median(row['docsExamined'] for row in stats),
        'median_keys_examined': median(row['keysExamined'] for row in stats),
        'winning_indexes': sorted(indexes),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movements', type=int, default=20000)
    parser.add_argument('--runs', type=int, default=5)
    args = parser.parse_args()
    if args.movements < 80 or args.runs < 1:
        parser.error('Cần ít nhất 80 biến động và 1 lượt đo.')
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    query = {'sku': 'BENCH-03', 'created_at': {
        '$gte': start + timedelta(minutes=args.movements // 8),
        '$lt': start + timedelta(minutes=args.movements // 3),
    }}
    index = 'idx_inventory_sku_date'
    scenario = Scenario('inventory_history', 'Lịch sử kho theo SKU và thời gian', 'inventory_movements', {
        'aggregate': 'inventory_movements', 'pipeline': movement_history_pipeline(query, 0, 20), 'cursor': {},
    }, index)
    try:
        with MongoClient(local_uri(), serverSelectionTimeoutMS=5000) as client:
            client.admin.command('ping')
            db = client['inventory_history_benchmark_' + uuid4().hex]
            try:
                insert_batches(db.inventory_movements, movement_rows(args.movements, start))
                before, baseline = measure_history(db, scenario, args.runs)
                db.inventory_movements.create_index([('sku', 1), ('created_at', -1), ('movement_id', 1)], name=index)
                after, indexed = measure_history(db, scenario, args.runs)
                if before != after:
                    raise RuntimeError('Trang lịch sử hoặc tổng số thay đổi sau khi thêm index.')
                print(pretty({'movements': args.movements, 'runs': args.runs, 'query': query,
                              'total': after['count'][0]['total'], 'page_items': len(after['items']),
                              'same_result': True, 'before': baseline, 'after': indexed}))
            finally:
                client.drop_database(db.name)
    except (ValueError, RuntimeError, PyMongoError) as error:
        print(f'Benchmark dừng ({type(error).__name__}). Kiểm tra instance MongoDB local riêng và cấu hình test.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
