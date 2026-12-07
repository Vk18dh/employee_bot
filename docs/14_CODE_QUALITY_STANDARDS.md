# 14. Code Quality Standards

## 1. Python Style & Conventions

All Python code in `backend/` and `scripts/` must follow **PEP 8** and project-specific engineering standards enforced from Day 1:

1. **Line Length:** Maximum `100` characters (configured in `.pylintrc`).
2. **Indentation:** 4 spaces; LF line endings.
3. **Naming Conventions:**
   - Modules, functions, methods, variables: `snake_case`
   - Classes, exceptions, Pydantic models: `PascalCase`
   - Module constants: `UPPER_SNAKE_CASE`
   - Avoid single-letter names except loop counters (`i`, `j`, `k`) or standard catches (`ex`, `e`).
4. **Type Hints (Mandatory):**
   - All function parameters, return types, and class attributes must carry explicit Python 3.11+ type annotations (`list[str]`, `dict[str, Any]`, `str | None`).
   - Avoid bare `Any` unless interfacing with untyped external SDK dictionaries.
5. **Docstrings:**
   - Every module, public class, and public function/method must have a concise Google-style docstring summarizing *purpose* (and *Args/Returns/Raises* where non-obvious).
   - Explain the *why* in inline comments; never narrate obvious syntax.

---

## 2. Structural & Modularity Rules

1. **Small Single-Purpose Functions:** Keep functions focused, with shallow nesting and early returns (`.pylintrc`: `max-args=6`, `max-branches=12`, `max-locals=15`, `max-returns=6`, `max-statements=50`).
2. **No Monolithic Files:** Keep individual modules concise (target `< 250–300` lines). Split large pipelines into cohesive sub-modules (e.g., `extractors.py`, `chunker.py`, `embedder.py`).
3. **No Duplicated Logic:** Extract shared helpers (e.g., Azure retry/backoff wrapper, token counting, OData filter sanitization) instead of copy-pasting across `retrieval/` and `ingestion/`.
4. **Dependency Injection:** Pass `AppSettings` and Azure client wrappers into services via FastAPI `Depends()` or constructor arguments—never instantiate global stateful SDK clients inside route functions.

---

## 3. Exception Handling & Logging Conventions

### 3.1 Explicit Exception Handling
- **Never** write bare `except:` or broad `except Exception: pass`.
- Catch specific SDK exceptions (`HttpResponseError`, `APIError`, `RateLimitError`, `ValueError`), log contextual metadata (`request_id`, operation, error type), and raise typed domain exceptions from `core/exceptions.py`.

### 3.2 Structured Logging
- Use Python's `logging` module configured in `core/logging.py` with structured fields (`timestamp`, `level`, `logger`, `request_id`, `event`, plus latency/token extras).
- Never use `print()` in `backend/app/` modules.
- Never log secrets, API keys, or connection strings.

---

## 4. Pylint Quality Gate (Mandatory)

- **Configuration:** Defined in `.pylintrc` and referenced in `pyproject.toml`.
- **Target Score:** **`>= 9.0 / 10`** across `backend/app` and `scripts/`.
- **Anti-Gaming Rule:** Do **not** insert `# pylint: disable=...` comments merely to inflate the score. Any inline disable must be accompanied by an inline justification explaining why the rule cannot reasonably apply (e.g., a FastAPI dependency injection signature).
- **Execution Command (Phase 2+):**
  ```powershell
  pylint backend/app scripts
  ```

---

## 5. Testing Expectations

- Every new service, guardrail rule, extractor, or API route added in Phase 2+ must ship with corresponding Pytest unit tests in the same commit/PR.
- All `pytest` assertions must remain strict—never relax or skip failing assertions to turn CI green.
