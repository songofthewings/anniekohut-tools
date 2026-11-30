# Java review checklist

Source of truth: Google Java Style Guide, or the project's Checkstyle config when present (the project config wins). Report a rule only when the diff breaks it.

| ID | Rule | Sev |
|---|---|---|
| JV-01 | No empty `catch` blocks and no `catch (Throwable)`/`catch (Exception)` that swallows. Handle, wrap with cause, or rethrow. | major |
| JV-02 | Close resources with try-with-resources (streams, connections, statements, readers). | major |
| JV-03 | Compare strings and boxed values with `equals`, not `==`. Put the known non-null value on the left. | major |
| JV-04 | Null safety: dereferences of values that can be null (map lookups, `Optional.get()` without a check, external input). | major |
| JV-05 | SQL by `PreparedStatement` parameters, never by concatenation; no command or path built from untrusted input. | critical |
| JV-06 | No secrets or credentials in code, logs or exception messages. | critical |
| JV-07 | Shared mutable state is thread-safe (no unsynchronised static mutable fields, no `SimpleDateFormat` shared between threads). | major |
| JV-08 | Names: `UpperCamelCase` types, `lowerCamelCase` methods and fields, `UPPER_SNAKE_CASE` constants, lowercase package names. | nit |
| JV-09 | No unused imports, wildcard imports, or commented-out code. | nit |
| JV-10 | Public API has Javadoc stating behaviour and exceptions. | minor |
| JV-11 | Use `@Override`; do not change `equals` without `hashCode`. | major |
| JV-12 | Logging through the project's logger with parameters (`log.info("x {}", x)`), no `System.out`/`printStackTrace`. | minor |
| JV-13 | Money and exact values use `BigDecimal`/integers, not `double`. | major |
| JV-14 | Off-by-one, empty-collection and integer overflow in loops, indexes, and arithmetic. | major |
