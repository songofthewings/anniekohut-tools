# PHP review checklist

Source of truth: PHP-FIG PER Coding Style (supersedes PSR-12) and the project's PHPStan/Psalm and PHP-CS-Fixer config (the project config wins). Report a rule only when the diff breaks it.

| ID | Rule | Sev |
|---|---|---|
| PH-01 | `declare(strict_types=1);` in new files when the project uses it; parameter, return and property types on new code. | minor |
| PH-02 | SQL via prepared statements with bound parameters; output escaped for its context (`htmlspecialchars`); no `eval`, `extract` on input, or `unserialize` on untrusted data. | critical |
| PH-03 | No secrets in code or logs; request data is validated before use; file paths from input are normalised and constrained. | critical |
| PH-04 | Use `===`/`!==`; beware loose comparison of strings and numbers and `in_array`/`array_search` without strict mode. | major |
| PH-05 | No error suppression with `@`; no empty `catch`; exceptions keep the previous exception as cause. | major |
| PH-06 | Null handling: `?->`, `??` and explicit checks for values that can be null (array keys, DB rows, `preg_match` results). | major |
| PH-07 | Names: `StudlyCaps` classes, `camelCase` methods, `UPPER_CASE` constants; PSR-4 file and namespace layout. | nit |
| PH-08 | No unused imports (`use`), variables, or dead code; one class per file. | nit |
| PH-09 | Public classes and methods have docblocks only where types cannot say it; behaviour and thrown exceptions are documented. | minor |
| PH-10 | No global state, `$GLOBALS`, or superglobals read deep in business code; inject dependencies. | minor |
| PH-11 | Money and exact values via integers or a decimal library, not `float`. | major |
| PH-12 | Off-by-one, empty-array and `count()`/`strlen` edge cases in loops and slices. | major |
