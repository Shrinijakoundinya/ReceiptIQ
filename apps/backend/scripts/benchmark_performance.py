"""Bounded Performance and Memory Benchmark Script for ReceiptIQ.

Measures actual response latencies (p50, p95, mean, max in ms) and peak memory allocation (KB)
across:
1. OpenCV Image & PDF Preprocessing (standard JPEG, high-resolution PNG, multi-page PDF).
2. Authenticated REST API & PostgreSQL SQL Aggregations with 50 seeded receipts across
   multiple months, categories, and currencies:
   - Paginated receipt listing (`GET /api/v1/receipts?limit=20&offset=0`)
   - Overview analytics (`GET /api/v1/analytics/overview`)
   - Monthly spending (`GET /api/v1/analytics/monthly-spending`)
   - Category breakdown (`GET /api/v1/analytics/category-breakdown`)
   - Top merchants (`GET /api/v1/analytics/top-merchants`)
   - CSV & JSON exports (`GET /api/v1/exports/receipts.csv`, `GET /api/v1/exports/receipts.json`)
"""

import io
import json
import statistics
import time
import tracemalloc
from typing import Dict, List
import uuid
from fastapi.testclient import TestClient

from app.api.v1.auth import reset_auth_rate_limiter
from app.main import app
from app.processors.image import ImagePreprocessor
from tests.fixtures import create_synthetic_image, create_synthetic_pdf


def percentile(data: List[float], pct: float) -> float:
    if not data:
        return 0.0
    s = sorted(data)
    idx = min(int(round((pct / 100.0) * (len(s) - 1))), len(s) - 1)
    return round(s[idx], 2)


def benchmark_preprocessing() -> Dict[str, dict]:
    preprocessor = ImagePreprocessor()
    workloads = {
        "standard_jpeg_600x800": (create_synthetic_image("BENCHMARK JPEG\nTOTAL $25.00", format="JPEG", size=(600, 800)), "image/jpeg"),
        "high_res_png_2400x3200": (create_synthetic_image("HIGH RES PNG\nTOTAL $140.00", format="PNG", size=(2400, 3200)), "image/png"),
        "pdf_document_single_page": (create_synthetic_pdf("BENCHMARK PDF\nTOTAL $99.00"), "application/pdf"),
    }
    results = {}
    for name, (payload, mime) in workloads.items():
        latencies = []
        tracemalloc.start()
        for _ in range(5):
            t0 = time.perf_counter()
            preprocessor.process(payload, mime_type=mime)
            latencies.append((time.perf_counter() - t0) * 1000.0)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        results[name] = {
            "input_bytes": len(payload),
            "iterations": 5,
            "mean_ms": round(statistics.mean(latencies), 2),
            "p50_ms": percentile(latencies, 50),
            "p95_ms": percentile(latencies, 95),
            "max_ms": round(max(latencies), 2),
            "peak_traced_memory_kb": round(peak_bytes / 1024.0, 2),
        }
    return results


def benchmark_api_and_database(seed_count: int = 50, iterations: int = 10) -> Dict[str, dict]:
    reset_auth_rate_limiter()
    with TestClient(app) as client:
        suffix = uuid.uuid4().hex[:8]
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"perf_{suffix}@receiptiq.local",
                "password": "PerfPassword123!",
                "full_name": "Benchmark Tenant",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        categories = ["groceries", "food-and-dining", "transportation", "utilities", "shopping", "travel"]
        currencies = ["USD", "USD", "USD", "EUR"]
        months = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]

        img_bytes = create_synthetic_image("PERF TEST RECEIPT\nTOTAL 42.00")
        for i in range(seed_count):
            up = client.post(
                "/api/v1/receipts/upload",
                files={"file": (f"perf_{i}.jpg", io.BytesIO(img_bytes), "image/jpeg")},
            )
            rid = up.json()["receipt_id"]
            amt = f"{15 + (i * 3)}.50"
            ym = months[i % len(months)]
            day = f"{(i % 25) + 1:02d}"
            cat = categories[i % len(categories)]
            curr = currencies[i % len(currencies)]
            client.put(
                f"/api/v1/receipts/{rid}/correct",
                json={
                    "merchant_name": f"Vendor {(i % 12) + 1}",
                    "transaction_date": f"{ym}-{day}",
                    "currency": curr,
                    "subtotal": amt,
                    "tax": "0.00",
                    "discount": "0.00",
                    "tip": "0.00",
                    "total": amt,
                    "line_items": [{"description": "Item", "quantity": "1.00", "unit_price": amt, "line_total": amt}],
                    "category_slug": cat,
                },
            )
            if i % 10 != 9:
                client.post(f"/api/v1/receipts/{rid}/approve", json={"notes": "Perf seed"})

        endpoints = {
            "GET /api/v1/receipts?limit=20&offset=0": "/api/v1/receipts?limit=20&offset=0",
            "GET /api/v1/analytics/overview": "/api/v1/analytics/overview",
            "GET /api/v1/analytics/monthly-spending": "/api/v1/analytics/monthly-spending?months=6",
            "GET /api/v1/analytics/category-breakdown": "/api/v1/analytics/category-breakdown",
            "GET /api/v1/analytics/top-merchants": "/api/v1/analytics/top-merchants?limit=10",
            "GET /api/v1/analytics/recent-expenses": "/api/v1/analytics/recent-expenses?limit=10",
            "GET /api/v1/exports/receipts.csv": "/api/v1/exports/receipts.csv",
            "GET /api/v1/exports/receipts.json": "/api/v1/exports/receipts.json",
            "GET /api/v1/exports/summary.csv": "/api/v1/exports/summary.csv",
        }

        endpoint_metrics = {}
        for label, url in endpoints.items():
            times_ms = []
            status_code = 0
            for _ in range(iterations):
                t0 = time.perf_counter()
                res = client.get(url)
                times_ms.append((time.perf_counter() - t0) * 1000.0)
                status_code = res.status_code
            endpoint_metrics[label] = {
                "http_status": status_code,
                "seeded_receipts": seed_count,
                "iterations": iterations,
                "mean_ms": round(statistics.mean(times_ms), 2),
                "p50_ms": percentile(times_ms, 50),
                "p95_ms": percentile(times_ms, 95),
                "max_ms": round(max(times_ms), 2),
            }
        return endpoint_metrics


if __name__ == "__main__":
    report = {
        "preprocessing_benchmarks": benchmark_preprocessing(),
        "api_and_sql_benchmarks_50_receipts": benchmark_api_and_database(seed_count=50, iterations=10),
    }
    print(json.dumps(report, indent=2))
