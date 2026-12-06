#!/bin/sh
# End-to-end run: invariant/unit/edge tests -> price sample book -> quick benchmark.
set -e
START=$(date +%s)
echo "==> [1/3] Test suite (unit + invariant + adversarial)"
python -m pytest -q -p no:cacheprovider
echo "==> [2/3] Pricing sample book"
python -m bondengine demo --book data/sample_book.json --out out/report.json
echo "==> [3/3] Quick benchmark"
python benchmarks/run_bench.py --quick
echo "==> Done in $(( $(date +%s) - START ))s"
