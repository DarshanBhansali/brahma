# healthcheck

## Goal
A `scripts/healthcheck.py` that prints `ok` and exits 0, with a test and a README line.

## Who uses it
The repo's own developers, from the command line.

## Checks
- Check 1: prints ok — `python3 scripts/healthcheck.py` prints exactly `ok` and exits 0.
- Check 2: tested — `python3 -m unittest discover -s tests -p "test_healthcheck*.py"` passes.
- Check 3: documented — README.md names scripts/healthcheck.py in one line.

## Design decisions
- Standard library only; no arguments in this version.

## Constraints
- Target runtime: Python 3.9 syntax and standard library (py39); tests run with python3.

## Open questions
(none)
