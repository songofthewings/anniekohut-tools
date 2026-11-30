# Python review checklist

Source of truth: PEP 8, PEP 257, and the project's `ruff` config. Where the project config disagrees with this list, the project config wins. Report a rule only when the diff breaks it. Severity in brackets is the default.

| ID | Rule | Sev |
|---|---|---|
| PY-01 | No bare `except:` and no `except Exception: pass`. Catch the narrowest type and handle or re-raise. | major |
| PY-02 | No mutable default arguments (`def f(x=[])`). | major |
| PY-03 | Compare to `None` with `is`. Use `==` only for values. | minor |
| PY-04 | Use `with` for files, locks, connections. No unclosed resources. | major |
| PY-05 | No `eval`/`exec`/`pickle.loads`/`yaml.load` on untrusted input; no `shell=True` with interpolated input; SQL via parameters, not string formatting. | critical |
| PY-06 | No secrets, tokens or passwords in code or in logs. | critical |
| PY-07 | Public modules, classes and functions have a docstring (PEP 257) that states behaviour, not a restatement of the name. | minor |
| PY-08 | Names: `snake_case` functions and variables, `PascalCase` classes, `UPPER_CASE` constants. | nit |
| PY-09 | Imports at top, grouped stdlib / third party / local; no wildcard imports; no unused imports or variables. | nit |
| PY-10 | Line length and formatting follow the project's `ruff`/`black` config. Do not report what the formatter fixes. | nit |
| PY-11 | Type hints on new public functions when the surrounding code uses them. | minor |
| PY-12 | No `print` for diagnostics in library code; use `logging` with lazy `%s` arguments. | minor |
| PY-13 | Time, randomness and I/O that tests need to control are injected, not hard-coded. | minor |
| PY-14 | Off-by-one, empty-input and `None` handling in loops and slices; integer vs float division. | major |
