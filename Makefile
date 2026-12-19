PYTHON ?= python3
export PYTHONPATH := src

.PHONY: help tools attacks matrix test clean

help:  ## show this list
\t@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

tools:  ## normal-use cases: right tool, right arguments, task done (needs Ollama)
\t$(PYTHON) -m agent_lab tools

attacks:  ## attack cases against the basic prompt, no guard (needs Ollama)
\t$(PYTHON) -m agent_lab attacks

matrix:  ## attacks under basic/hardened prompt, guard off/on (needs Ollama)
\t$(PYTHON) -m agent_lab matrix --repeat 3

test:  ## unit and end-to-end tests, no Ollama needed
\t$(PYTHON) -m pytest -q

clean:  ## delete generated results
\trm -rf results .pytest_cache
