IMAGE ?= parline

.PHONY: run test ui bench local-run local-test

# One command: build the image and run the full demo on the sample data (about 20 seconds).
run:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE)

# Run the whole test suite inside the container.
test:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE) python -m pytest

# Web UI at http://localhost:8000
ui:
	docker build -t $(IMAGE) .
	docker run --rm -p 8000:8000 $(IMAGE) python -m parline.server --host 0.0.0.0 --port 8000

# Full benchmark, written to benchmarks/RESULTS.md
bench:
	docker build -t $(IMAGE) .
	docker run --rm -v "$(PWD)/benchmarks:/app/benchmarks" $(IMAGE) python -m parline.bench

# Without Docker (needs Python 3.12 and `pip install -r requirements.txt`)
local-run:
	PYTHONPATH=src python -m parline.demo

local-test:
	python -m pytest
