test:
	python3 -m unittest discover -s tests -v
benchmark:
	python3 benchmark/run_benchmark.py && python3 benchmark/correction_benchmark.py
demo:
	python3 examples/quickstart_guard.py && ./veritas-gemini --demo "When was the Eiffel Tower completed?"
all: test benchmark demo
