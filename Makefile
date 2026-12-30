PYTHON ?= python3

.PHONY: test check example native benchmark

test:
	$(PYTHON) -m unittest discover -s tests -v

check:
	$(PYTHON) prototype/frost.py --check examples/hello.frost

example:
	$(PYTHON) prototype/frost.py examples/hello.frost

native:
	mkdir -p build
	$(PYTHON) -m prototype.compiler examples/native_numeric.frost -o build/native_numeric
	./build/native_numeric

benchmark:
	$(PYTHON) -m benchmarks.bench --repeats 5
