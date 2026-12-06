IMAGE := yubi-bond-engine:1.0.0
PY    := PYTHONPATH=src:. python3

.PHONY: run build local install test demo bench clean

run: build                 ## One command: build image + tests + demo + benchmark
	docker run --rm $(IMAGE)

build:
	docker build -t $(IMAGE) .

install:                   ## Local (no Docker) setup
	python3 -m pip install -r requirements.lock

local: test demo           ## Same pipeline without Docker
	$(PY) benchmarks/run_bench.py --quick

test:
	$(PY) -m pytest

demo:
	$(PY) -m bondengine demo

bench:                     ## Full benchmark -> benchmarks/results.md
	$(PY) benchmarks/run_bench.py --out benchmarks/results.md

clean:
	rm -rf out .pytest_cache .hypothesis
