.PHONY: run test benchmark

run:
	docker build -t yubi-bondengine .
	docker run --rm yubi-bondengine

test:
	docker build -t yubi-bondengine .
	docker run --rm yubi-bondengine python -m unittest discover -s tests -v

benchmark:
	python benchmarks/benchmark.py
