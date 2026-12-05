.PHONY: run test benchmark wordcount

run:
	docker build -t yubi-bondengine .
	docker run --rm yubi-bondengine

test:
	docker build --target test -t yubi-bondengine-test .
	docker run --rm yubi-bondengine-test

benchmark:
	python benchmarks/benchmark.py
	python benchmarks/phase8_batch_benchmark.py
	python benchmarks/phase9_benchmark.py
	python benchmarks/phase9_scale_benchmark.py

wordcount:
	python scripts/check_submission_wordcount.py
