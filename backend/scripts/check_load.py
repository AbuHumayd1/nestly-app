import csv
import sys
with open(sys.argv[1], newline="", encoding="utf-8-sig") as handle:
    rows = list(csv.DictReader(handle))
total = next(row for row in rows if row["Name"] == "Aggregated")
requests = int(total["Request Count"])
failures = int(total["Failure Count"])
p95 = float(total["95%"])
print(f"Foundation: {requests} requests; {failures} failures; p95={p95}ms")
assert requests >= 500, "Insufficient workload"
assert failures / requests < 0.001, "Error budget exceeded"
assert p95 < 300, "Latency budget exceeded"
