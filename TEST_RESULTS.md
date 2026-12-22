# Test Results

Validation performed on December 21, 2026.

## Local Unit Tests

- Python 3.12, macOS ARM64
- Total: 27 passed, 0 failed
- Final execution time: 1.93 seconds

## Docker Unit Tests

- Python 3.12, Linux AMD64
- Docker image build: Passed
- Total: 27 passed, 0 failed
- Execution time: 10.84 seconds

## Code Quality

- Dependency lock file validation: Passed
- All applicable pre-commit checks: Passed
- Ruff linting and formatting: Passed
- Secret and private-key detection: Passed
- Git whitespace validation: Passed

## Harmony Regression Tests

The deployed Compositor service passed the following
regression tests in both Harmony SIT and UAT:

- MISR DHR natural-color RGB compositing
- OPERA RTC-S1 dual-polarization RGBA compositing

Reference hash comparisons using earthdata-hashdiff passed.

Regression test PR:
https://github.com/nasa/harmony-regression-tests/pull/358

The regression tests were approved and merged on December 21, 2026.

## Configuration

The updated runtime uses a collection-level configuration registry
and no longer calls UMM-Var RelatedURL configuration discovery.
