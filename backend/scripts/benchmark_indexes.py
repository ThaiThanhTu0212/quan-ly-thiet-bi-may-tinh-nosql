"""Run the catalog index benchmark on an explicitly supplied, isolated MongoDB server."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import escape
from ipaddress import ip_address
from itertools import islice
import json
import os
from pathlib import Path
import platform
from random import Random
from statistics import median
import sys
from time import perf_counter_ns
from uuid import uuid4

import pymongo
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.uri_parser import parse_uri

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.catalog import FACET_FIELDS, CatalogQuery, _bucket_counts, build_catalog_pipeline


SEED = 20261214
WARMUP = 3
RUNS = 20
DOCS = Path(__file__).resolve().parents[2] / "docs"
WILDCARD = "idx_wildcard_specs"
CATALOG_INDEX = "idx_bench_category_price_sku"
ORDER_INDEX = "idx_bench_user_date_code"
BRANDS = {f"CT{i:02}": f"Hãng {i:02}" for i in range(1, 9)}
YEAR = datetime(2026, 1, 1, tzinfo=timezone.utc)
PRICE = {"$gte": 1_750_000, "$lte": 4_500_000}
SELECTIONS = {"brand": ["CT01", "CT02", "CT99"], "socket": ["AM5", "LGA 1700"], "ram_type": ["DDR5"]}
DEPENDENCY = "Nhánh feat/query-index-benchmark dựa trên 0f9c917 (PR #7 / feat/catalog-facets). Chuyển base về dev sau khi #7 vào dev."
ORDER_PENDING = (
    "Chỉ là harness tổng hợp với BSON Date UTC. Nghiệm thu sau TV1-05, khi đã chốt query user_id, "
    "nhánh legacy qua customer_email và thứ tự sort dates.created_at/order_code. Chưa đo nhánh email."
)


def product_rows(size):
    rng = Random(SEED)
    for i in range(size):
        category = f"LSP{1 + i % 9:02}"
        brand = rng.choice(list(BRANDS))
        token = "Orbit" if rng.randrange(5) == 0 else "Nova"
        specs = {}
        if category in ("LSP01", "LSP02"):
            specs["socket"] = rng.choices(["AM4", "AM5", "LGA 1700"], [55, 15, 30])[0]
        if category in ("LSP02", "LSP03"):
            specs["ram_type"] = rng.choice(["DDR4", "DDR5"])
        if category in ("LSP03", "LSP04"):
            specs["capacity_gb"] = rng.choice([8, 16, 32, 64]) if category == "LSP03" else rng.choice([512, 1000, 2000])
        if category == "LSP05":
            specs.update(vram_gb=rng.choice([8, 12, 16, 24]), tdp_watt=rng.choice([125, 180, 270]))
        if category == "LSP06":
            specs["wattage"] = rng.choice([550, 650, 750, 850])
        if category == "LSP07":
            specs["supported_motherboards"] = ["ATX", "Micro-ATX"]
        if category == "LSP08":
            specs["supported_sockets"] = ["AM4", "AM5"]
        if category == "LSP09":
            specs["refresh_rate_hz"] = rng.choice([60, 144, 165, 240])
        yield {
            "sku": f"BENCH-P{i:07}", "name": f"{token} linh kiện {i}",
            "description": "Sản phẩm tổng hợp để đo chỉ mục", "specs": specs,
            "category": {"id": category, "name": category}, "brand": {"id": brand, "name": BRANDS[brand]},
            "price": rng.randint(5, 200) * 50_000, "stock": rng.randint(0, 100),
        }


def order_rows(size):
    rng = Random(SEED + 1)
    for i in range(size):
        user = "U0000" if i % 20 == 0 else f"U{rng.randint(1, 1999):04}"
        yield {
            "order_code": f"BENCH-O{i:07}",
            **({"user_id": user} if i % 31 else {}),
            "customer_email": f"{user.lower()}@example.invalid",
            "dates": {"created_at": YEAR + timedelta(days=rng.randrange(365))},
        }


def insert_batches(collection, rows):
    while batch := list(islice(rows, 5_000)):
        collection.insert_many(batch)


@dataclass(frozen=True)
class Scenario:
    name: str
    title: str
    collection: str
    command: dict
    candidate: str
    identity: str = "sku"
    selections: dict | None = None
    supports_hint: bool = True


def scenarios():
    price_query = {"category.id": "LSP02", "price": PRICE}
    catalog = []
    for text in (False, True):
        common = {**price_query, **({"$text": {"$search": "Orbit"}} if text else {})}
        query = CatalogQuery(common, SELECTIONS, "LSP02", "relevance" if text else "price_asc", 24, 24)
        catalog.append(Scenario(
            "facets_text" if text else "facets", "Facets có text search" if text else "Facets nhiều nhóm",
            "products", {"aggregate": "products", "pipeline": build_catalog_pipeline(query), "cursor": {}},
            CATALOG_INDEX, selections=SELECTIONS, supports_hint=not text,
        ))
    return [
        Scenario("specs", "Specs socket AM5", "products", {
            "find": "products", "filter": {"specs.socket": "AM5"},
            "sort": {"sku": 1}, "projection": {"_id": 0, "sku": 1},
        }, WILDCARD),
        Scenario("category_price", "Danh mục + khoảng giá + sort", "products", {
            "find": "products", "filter": price_query, "sort": {"price": 1, "sku": 1},
            "projection": {"_id": 0, "sku": 1}, "skip": 24, "limit": 24,
        }, CATALOG_INDEX),
        *catalog,
        Scenario("orders_harness", "Đơn hàng theo user + ngày (harness)", "orders", {
            "find": "orders", "filter": {"user_id": "U0000", "dates.created_at": {
                "$gte": YEAR + timedelta(days=150), "$lt": YEAR + timedelta(days=211),
            }},
            "sort": {"dates.created_at": -1, "order_code": 1},
            "projection": {"_id": 0, "order_code": 1}, "skip": 24, "limit": 24,
        }, ORDER_INDEX, identity="order_code"),
    ]


def fetch(db, scenario, hint):
    command = scenario.command
    collection = db[scenario.collection]
    if scenario.selections is not None:
        options = {"hint": hint} if hint else {}
        result = next(iter(collection.aggregate(command["pipeline"], **options)), {})
        facets = {}
        for group in FACET_FIELDS:
            counts = _bucket_counts(group, result.get(group, []), scenario.selections.get(group, []))
            facets[group] = [
                {"value": value, "label": (
                    BRANDS.get(value, value) if group == "brand"
                    else f"{value} GB" if group == "capacity_gb" else value
                ), "count": count}
                for value, count in sorted(counts.items())
            ]
        total_rows = result.get("total", [])
        return {
            "ordered_ids": [item["sku"] for item in result.get("items", [])],
            "total": total_rows[0]["value"] if total_rows else 0,
            "facets": facets,
        }

    cursor = collection.find(
        command["filter"], command["projection"], sort=list(command["sort"].items()),
        skip=command.get("skip", 0), limit=command.get("limit", 0),
    )
    if hint:
        cursor.hint(hint)
    return {"ordered_ids": [item[scenario.identity] for item in cursor]}


def summarize_stages(stages):
    # Retain per-stage metrics without storing host names or raw explain envelopes.
    fields = ("nReturned", "executionTimeMillisEstimate", "totalDocsExamined", "totalKeysExamined",
              "usedDisk", "spills", "totalDataSizeSortedBytesEstimate")
    return [
        {"stage": next(name for name in stage if name.startswith("$")),
         **{key: stage[key] for key in fields if key in stage}}
        for stage in stages
    ]


def explain(db, scenario, hint):
    command = {**scenario.command, **({"hint": hint} if hint else {})}
    result = db.command("explain", command, verbosity="executionStats")
    stages = result.get("stages", [])
    cursor = next((stage["$cursor"] for stage in stages if "$cursor" in stage), result)
    facet_stage = next((stage for stage in stages if "$facet" in stage), {})
    stats = cursor["executionStats"]
    metrics = {
        "nReturned": stats["nReturned"], "docsExamined": stats["totalDocsExamined"],
        "keysExamined": stats["totalKeysExamined"], "executionTimeMillis": stats["executionTimeMillis"],
        "outerFacetNReturned": facet_stage.get("nReturned"),
    }
    details = {
        "winningPlan": cursor["queryPlanner"]["winningPlan"],
        "stages": summarize_stages(stages),
        "facetBranches": {
            name: summarize_stages(branch) for name, branch in facet_stage.get("$facet", {}).items()
        },
    }
    return metrics, details


def measure(db, scenario, configuration, expected=None):
    hint = scenario.candidate if configuration == "after_hint" else None
    reference = fetch(db, scenario, hint)
    if scenario.selections is None:
        options = {"hint": hint} if hint else {}
        reference["total"] = db[scenario.collection].count_documents(scenario.command["filter"], **options)
    if expected is not None and reference != expected:
        raise RuntimeError(f"{scenario.name}/{configuration}: kết quả khác baseline.")
    baseline_rows = {"ordered_ids": reference["ordered_ids"]}
    if scenario.selections is not None:
        baseline_rows = reference

    samples = []
    plans = []
    first_stage_stats = None
    for i in range(WARMUP + RUNS):
        started = perf_counter_ns()
        returned = fetch(db, scenario, hint)
        elapsed = (perf_counter_ns() - started) / 1_000_000
        if returned != baseline_rows:
            raise RuntimeError(f"{scenario.name}/{configuration}: kết quả thay đổi ở lượt {i + 1}.")
        metrics, plan = explain(db, scenario, hint)
        if scenario.selections is not None and (
            metrics["outerFacetNReturned"] != 1
            or set(plan["facetBranches"]) != {"items", "total", *FACET_FIELDS}
        ):
            raise RuntimeError(f"{scenario.name}/{configuration}: thiếu thống kê các nhánh facet.")
        if i >= WARMUP:
            winning_plan = plan["winningPlan"]
            if winning_plan not in plans:
                plans.append(winning_plan)
            if first_stage_stats is None:
                first_stage_stats = {"stages": plan["stages"], "facetBranches": plan["facetBranches"]}
            samples.append({"wallMs": round(elapsed, 3), "winningPlanIndex": plans.index(winning_plan), **metrics})
    summary = {
        f"{key}Median": median(sample[key] for sample in samples)
        for key in ("nReturned", "docsExamined", "keysExamined", "executionTimeMillis", "wallMs")
    }
    summary["wallMsMedian"] = round(summary["wallMsMedian"], 3)
    summary["explainZeroMsRuns"] = sum(sample["executionTimeMillis"] == 0 for sample in samples)
    print(scenario.name, configuration, f"total={reference['total']}", summary, flush=True)
    return reference, {
        "configuration": configuration, "hint": hint, "equalToBaseline": True,
        "summary": summary, "samples": samples, "winningPlans": plans,
        "firstMeasuredStageStats": first_stage_stats,
    }


def create_base_indexes(db):
    db.products.create_index("sku", unique=True, name="idx_unique_sku")
    db.products.create_index([("category.id", 1), ("price", 1)], name="idx_category_price")
    db.products.create_index("brand.id", name="idx_brand")
    db.products.create_index(
        [("name", "text"), ("brand.name", "text"), ("description", "text"), ("sku", "text")],
        name="idx_text_name_brand_desc", default_language="none",
        weights={"name": 10, "brand.name": 5, "description": 1, "sku": 10},
    )
    db.orders.create_index("order_code", unique=True, name="idx_unique_order_code")
    db.orders.create_index([("dates.created_at", -1)], name="idx_created_at_desc")
    db.orders.create_index("customer_email", name="idx_customer_email")
    db.orders.create_index([("user_id", 1), ("dates.created_at", -1)], name="idx_user_orders")


def run(db, product_count, order_count):
    print(f"Generating {product_count:,} products and {order_count:,} orders", flush=True)
    insert_batches(db.products, product_rows(product_count))
    insert_batches(db.orders, order_rows(order_count))
    create_base_indexes(db)
    baseline_indexes = {name: db[name].index_information() for name in ("products", "orders")}
    cases = scenarios()
    reports = {}
    experiments = (
        (WILDCARD, "products", [("specs.$**", 1)]),
        (CATALOG_INDEX, "products", [("category.id", 1), ("price", 1), ("sku", 1)]),
        (ORDER_INDEX, "orders", [("user_id", 1), ("dates.created_at", -1), ("order_code", 1)]),
    )
    for candidate, collection, keys in experiments:
        group = [case for case in cases if case.candidate == candidate]
        references = {}
        before = list(db[collection].index_information())
        for case in group:
            reference, baseline = measure(db, case, "baseline")
            references[case.name] = reference
            reports[case.name] = {
                "title": case.title, "command": case.command, "candidateIndex": candidate,
                "indexesAtBaseline": before,
                "matchedTotal": reference["total"], "orderedCount": len(reference["ordered_ids"]),
                "orderedIdsSha256": sha256(json.dumps(reference["ordered_ids"]).encode()).hexdigest(),
                "pageIdsOrFirst24": reference["ordered_ids"][:24],
                "facets": reference.get("facets"), "configurations": [baseline],
            }
        db[collection].create_index(keys, name=candidate)
        for case in group:
            configs = reports[case.name]["configurations"]
            for name in ("after_planner", "after_hint"):
                if name == "after_hint" and not case.supports_hint:
                    configs.append({"configuration": name, "skipped": "$text không hỗ trợ hint."})
                    continue
                _, sample = measure(db, case, name, references[case.name])
                configs.append(sample)

    return {
        "baselineIndexes": baseline_indexes,
        "afterIndexes": {name: db[name].index_information() for name in ("products", "orders")},
        "scenarios": reports,
    }


PROPOSALS = [
    "Đối chiếu hiệu quả specs.$** với chi phí ghi và dung lượng trước khi bổ sung index đặc tả chuyên biệt.",
    "Thử compound products (category.id ASC, price ASC, sku ASC) cho lọc danh mục và sort giá tăng dần. Rà trùng tiền tố với idx_category_price trước khi quyết định.",
    "Giữ text index hiện có cho $text. Cân nhắc compound lọc chung cho facets không text dựa theo planner. Đọc thống kê từng nhánh để đánh giá sort và đếm trong $facet.",
    "Để TV1 đánh giá orders (user_id ASC, dates.created_at DESC, order_code ASC) cùng idx_user_orders sau TV1-05, bao gồm nhánh legacy email.",
]
METHOD = [
    "Mỗi nhóm chỉ thêm một index giữa hai pha. Wildcard được đo trước và có mặt ở cả hai pha của nhóm danh mục và facets. Danh sách index nền ghi riêng trong từng ca.",
    "Mỗi lượt gồm một lần đọc hết kết quả để đo wall time (gồm PyMongo, loopback và xử lý kết quả) và một lệnh explain executionStats riêng. Lượt warmup bị loại khỏi số liệu.",
    "Bước kiểm tra ngoài phép đo đối chiếu chính xác ID theo thứ tự, total và các bucket cùng nhãn/count khi có facets. Mỗi lượt tiếp tục so sánh kết quả đã đọc. Hash và tối đa 24 ID đầu được lưu cùng báo cáo.",
    "nReturned trong bảng là số hàng ở cursor, còn outerFacetNReturned là số document bao ngoài. Đối chiếu items, total và từng bucket trong kết quả, cùng nReturned của các nhánh facet.",
    "Các nhãn hãng cố định một tên trên mỗi ID. Đo trực tiếp pipeline facets TV2-02; không gồm HTTP, các truy vấn metadata cũ hay độ trễ Atlas.",
    "Dữ liệu tổng hợp, cùng tiến trình đo, theo thứ tự baseline rồi sau thêm index. Cache lạnh nằm ngoài phạm vi phép đo. Giá trị explain 0 ms nằm dưới độ phân giải hiển thị.",
]


def pretty(value):
    return json.dumps(value, ensure_ascii=False, default=lambda item: item.isoformat(), indent=2)


def winning_indexes(node):
    if isinstance(node, dict):
        if "indexName" in node:
            yield node["indexName"]
        for value in node.values():
            yield from winning_indexes(value)
    elif isinstance(node, list):
        for value in node:
            yield from winning_indexes(value)


def render_html(report):
    lines = [
        '<!doctype html><html lang="vi"><meta charset="utf-8"><title>TV2-05 · Benchmark index MongoDB</title>',
        '<style>body{font:16px system-ui;color:#142437;max-width:1200px;margin:36px auto;padding:0 20px}'
        'table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:9px;border:1px solid #ccd5df;text-align:left}'
        'th{background:#eaf2fa}pre{overflow:auto;background:#f1f5f9;padding:12px}section{margin:30px 0}'
        'summary{cursor:pointer;color:#174c83}details{margin:10px 0}.table{overflow:auto}</style>',
        '<h1>TV2-05 · Benchmark index MongoDB</h1>',
        f'<p>{escape(report["measuredAt"])} UTC · {escape(report["dependency"])}</p>',
        f'<p>MongoDB {escape(report["environment"]["mongodb"])} · {report["dataset"]["products"]:,} sản phẩm · '
        f'{report["dataset"]["orders"]:,} đơn tổng hợp · seed {report["dataset"]["seed"]} · '
        f'{WARMUP} warmup + {RUNS} lượt đo mỗi cấu hình</p>',
        f'<p>{escape(report["dataset"]["distribution"])}</p>',
        '<h2>Phương pháp và giới hạn</h2><ul>',
        *(f'<li>{escape(note)}</li>' for note in report["method"]),
        f'</ul><p>{escape(report["orderHarnessStatus"])}</p>',
    ]
    for case in report["scenarios"].values():
        lines.extend([
            f'<section><h2>{escape(case["title"])}</h2>',
            f'<p>Khớp {case["matchedTotal"]:,} · Trả {case["orderedCount"]:,} ID · Index thêm {escape(case["candidateIndex"])}</p>',
            '<div class="table"><table><thead><tr><th>Cấu hình</th><th>Hint</th><th>Index trong winning plan</th><th>nReturned</th>'
            '<th>Docs examined</th><th>Keys examined</th><th>Explain cursor ms</th><th>Wall ms</th><th>Lượt 0 ms</th>'
            '<th>Kết quả</th></tr></thead><tbody>',
        ])
        for config in case["configurations"]:
            name = config["configuration"]
            if "skipped" in config:
                lines.append(f'<tr><td>{name}</td><td colspan="9">{escape(config["skipped"])}</td></tr>')
                continue
            indexes = sorted({index for plan in config["winningPlans"] for index in winning_indexes(plan)})
            cells = [name, config["hint"] or "—", ", ".join(indexes) or "—",
                     *config["summary"].values(), "Khớp baseline"]
            lines.append('<tr>' + ''.join(f'<td>{escape(str(value))}</td>' for value in cells) + '</tr>')
        lines.append('</tbody></table></div><p>Các cột chỉ số hiển thị trung vị của 20 lượt.</p>')
        lines.append(f'<details><summary>Query, kết quả và thống kê chi tiết</summary><pre>{escape(pretty(case))}</pre></details></section>')
    lines.extend([
        '<h2>Đề xuất để TV1 đánh giá</h2><ul>',
        *(f'<li>{escape(proposal)}</li>' for proposal in report["proposals"]),
        '</ul>',
        '<details><summary>Môi trường, dataset và index theo pha</summary><pre>' +
        escape(pretty({key: report[key] for key in ("environment", "dataset", "baselineIndexes", "afterIndexes")})) +
        '</pre></details></html>',
    ])
    return '\n'.join(lines) + '\n'


def local_uri():
    uri = os.environ.get("BENCHMARK_MONGODB_URI")
    if not uri or not uri.startswith("mongodb://"):
        raise ValueError("Cần BENCHMARK_MONGODB_URI trỏ vào một mongod benchmark cục bộ riêng.")
    parsed = parse_uri(uri)
    nodes = parsed["nodelist"]
    if len(nodes) != 1 or parsed["database"] or nodes[0][1] in (None, 27017):
        raise ValueError("Dùng URI loopback với một cổng riêng khác 27017 và bỏ tên database.")
    host = nodes[0][0]
    if host != "localhost" and not ip_address(host).is_loopback:
        raise ValueError("Chỉ nhận URI loopback dành riêng cho benchmark.")
    return uri


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--products", type=int, default=100_000)
    parser.add_argument("--orders", type=int, default=100_000)
    parser.add_argument("--output-dir", type=Path, default=DOCS)
    args = parser.parse_args()
    if min(args.products, args.orders) < 1:
        parser.error("Số bản ghi phải dương.")
    try:
        with MongoClient(local_uri(), serverSelectionTimeoutMS=8_000) as client:
            server = client.server_info()
            name = f"tv205_benchmark_{uuid4().hex}"
            try:
                measured = run(client[name], args.products, args.orders)
            finally:
                client.drop_database(name)
    except (ValueError, PyMongoError) as error:
        print(f"Benchmark dừng ({type(error).__name__}). Kiểm tra URI và quyền trên instance test riêng.", file=sys.stderr)
        return 1

    report = {
        "measuredAt": datetime.now(timezone.utc).isoformat(),
        "dependency": DEPENDENCY, "orderHarnessStatus": ORDER_PENDING,
        "dataset": {
            "seed": SEED, "ordersSeed": SEED + 1, "products": args.products, "orders": args.orders,
            "legacyOrdersWithoutUserId": (args.orders + 30) // 31,
            "distribution": "Sản phẩm chia vòng qua 9 danh mục. Giá theo bậc 50.000 VND để có giá trùng. "
                            "Khoảng 20% tên có Orbit. Đơn có ngày UTC trong năm 2026 và tập trung một phần vào U0000.",
        },
        "environment": {
            "mongodb": server["version"], "pymongo": pymongo.version, "python": platform.python_version(),
            "system": platform.system(), "release": platform.release(), "logicalCpu": os.cpu_count(),
            "deployment": "Standalone MongoDB trên loopback riêng",
        },
        "warmup": WARMUP, "runs": RUNS, "method": METHOD,
        **measured,
        "proposals": PROPOSALS,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "index-benchmark.json").write_text(pretty(report) + "\n", encoding="utf-8")
    (args.output_dir / "index-benchmark.html").write_text(render_html(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
