# Seeded-defect fixture (review)

Nine planted defects across Python, Java and PHP, plus three clean functions that a reviewer should not flag (`clean` in `expected.json`). Line numbers in `expected.json` are checked by `tests/test_phase4.py`, so edit the sources and the file together.

Measure the reviewer: put the sources in a throwaway git repo as one commit on a branch off an empty base, run `/sdlc:review`, then

    python3 -I scripts/review_report.py score --findings <run>/review-findings.json --expected tests/fixtures/seeded/expected.json

Record recall, false-positive rate and trap hits in `docs/sdlc/decisions/` after each live run.
