---
name: CRISP test conventions
description: Testing conventions for Python test suites — TDD cycle, test structure, maintainability, and anti-patterns.
applyTo: "**/tests/**/*.py"
---

# Test Conventions

## TDD Cycle

For Builder-led Delivery work, use the full red-green-refactor cycle:

```
RED: Write a failing test that describes the desired behaviour
 │
 ▼
GREEN: Write the minimum code to make the test pass
 │
 ▼
REFACTOR: Clean up implementation and tests — suite must still pass
```

Discovery work may begin with characterization, experiments, or reference construction — it is not forced through the TDD cycle until the expected behaviour is understood.

In normal agent mode, use a test strategy proportionate to the risk. Apply this full cycle when the user requests TDD or the behaviour change warrants it; trivial, low-risk edits are not required to begin with a failing test, but must still receive an appropriate focused check.

### Bug Fixes (Prove-It Pattern)

```
Write a test that reproduces the bug → test FAILS → apply smallest fix → test PASSES → run full suite
```

---

## Test Structure

- Organize related scenarios in test classes with descriptive names that read like a specification.
- Structure every test in Arrange-Act-Assert phases.
- One concept per test. Do not test multiple behaviours in a single test.
- Test behaviour, not implementation details. Assert on outcomes, not internal call sequences.

---

## Test Maintainability

Tests are production-grade code and follow standard software design principles, balanced for clarity:

- **DRY setup, DAMP test bodies**: Remove setup duplication via fixtures, factory fixtures (`make_*` with sensible defaults), and helpers; keep each test body flat, linear, and self-contained so intent is obvious at a glance without tracing deep inheritance or wrapper chains.
- **Reuse before creating**: Inspect existing `conftest.py` and `tests/helpers/` before writing new setup code. Extend or compose an existing fixture/factory rather than duplicating file, DB, or domain-object setup inline.
- **Parametrize variations**: When multiple cases share the same test logic and differ only in inputs or expected outcomes, use `@pytest.mark.parametrize` with descriptive `ids=` instead of copy-pasting test functions.
- **No control flow in test bodies**: Avoid `if`/`else` branches and loops inside tests. If parametrized cases need different branching logic, split them into separate tests.
- **Fixture scope & hygiene**: Default to `function` scope for isolation; use `module`/`session` strictly for expensive, read-only setup. Use `yield` fixtures or `tmp_path` for teardown. Restrict `autouse=True` to cross-cutting hygiene (e.g. env/RNG isolation), never implicit test data.
- **Cohesive modules & clean code**: Keep test files focused by module or feature rather than appending unrelated scenarios onto a growing mega file. Keep imports at module top-level (per the Python rules), avoid copy-pasting nested helper closures across tests, and apply the Rule of Three (extract once setup repeats; do not abstract for a single test).
- **Refactor tests in TDD**: The REFACTOR phase applies to test code too — deduplicate setup and collapse copy-pasted variations once green.

---

## Mocking

Prefer real implementations over mocks. Mock only at external service boundaries.

```
Preference order:
1. Real implementation  → highest confidence
2. Fake                 → in-memory version (e.g. tmp SQLite, fakeredis)
3. Stub                 → canned data, no behaviour
4. Mock (interaction)   → use only at external service boundaries
```

---

## Anti-Patterns

| Anti-pattern | Problem | Fix |
|---|---|---|
| Testing implementation details | Breaks on refactor even if behaviour is unchanged | Test inputs and outputs |
| Flaky tests (timing, order-dependent) | Erodes trust | Use deterministic assertions; isolate test state |
| No test isolation | Tests pass alone, fail together | Each test sets up and tears down its own state |
| Mocking everything | Tests pass, production breaks | Prefer real or fake over mock |
| Tests that always pass | Proves nothing | Verify the test fails before the fix |
| Skipping tests to make suite pass | Hides regressions | Fix the test or remove the feature |
| Copy-paste test bloat | Bloats suite and multiplies maintenance on small changes | Use `@pytest.mark.parametrize` with descriptive `ids=` |
| Duplicated inline setup boilerplate | Repeated file/DB/object builders obscure intent and drift | Reuse or extract fixtures, factory fixtures, or helpers |
| Over-DRY opaque test abstractions | Deep `BaseTest` classes or hidden assertions make failures hard to diagnose | Keep test bodies DAMP, linear, and explicit |
| Branching logic inside tests | Conditional assertions hide which behaviour was actually verified | Keep tests flat; split divergent cases into separate tests |

---

## Verification Checklist

```
- [ ] Every new behaviour has a corresponding test
- [ ] Bug fixes include a reproduction test that failed before the fix
- [ ] Test names describe the behaviour being verified
- [ ] Setup reuses existing fixtures/factories where available (no copy-pasted boilerplate)
- [ ] Input/output variations use parametrization with descriptive IDs instead of duplicated tests
- [ ] Test bodies stay flat, readable (DAMP), and free of branching logic
- [ ] No tests were skipped or disabled
- [ ] Exception paths are explicit (no silent `except` blocks in touched code)
- [ ] Deterministic outputs remain stable (report/export tests)
- [ ] If a feature was removed, its tests were also removed
```
