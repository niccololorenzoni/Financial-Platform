# Study progress: bilingual comments (EN | IT)

Style: ONLY a short `# >> [type] EN: ... | IT: ...` appended at the END of existing code lines.
No line is ever added or removed: line numbers stay identical to the original files.
Check after each file: py_compile + same `wc -l` + each line = original or original + comment + code identical (AST).

## Done
- [x] main.py (26 lines, unchanged count)

## To do
- [x] 1. src/config.py
- [x] 2. src/ui/app.py
- [x] 3. src/modules/__init__.py
- [x] 4. src/data/service.py
- [x] 5. src/data/refresh.py
- [x] 6. src/providers/__init__.py
- [x] 6. src/providers/base.py
- [x] 6. src/providers/yahoo.py
- [x] 6. src/providers/mock.py
- [x] 7. src/data/database.py
- [x] 7. src/data/repository.py
- [x] 7. src/data/seed.py
- [x] 8. src/ui/components.py
- [x] 8. src/ui/home.py
- [x] 9. src/modules/_common.py
- [x] 9. src/modules/_price_view.py
- [x] 9. src/modules/_compare.py
- [x] 9. src/modules/commodities.py
- [x] 9. src/modules/fixed_income.py
- [x] 9. src/modules/equity.py
- [x] 9. src/modules/generic.py
- [x] 10. src/analytics/__init__.py
- [x] 10. src/analytics/_helpers.py
- [x] 10. src/analytics/compare.py
- [x] 10. src/analytics/dividends.py
- [x] 10. src/analytics/overview.py
- [x] 10. src/analytics/performance.py
- [x] 10. src/analytics/periods.py
- [x] 10. src/analytics/rates.py
- [x] 10. src/analytics/returns.py
- [x] 10. src/analytics/risk.py
- [x] 10. src/analytics/seasonality.py
- [x] 10. src/analytics/stats.py
- [x] 11. src/export.py
- [x] 12. src/auth/__init__.py
- [x] 12. src/auth/commands.py
- [x] 12. src/auth/otp.py
- [x] 12. src/auth/passwords.py
- [x] 12. src/auth/service.py
- [x] 12. src/auth/store.py
- [x] 12. src/auth/web.py
- [x] 13. desktop.py
- [x] 13. manage.py

## Final check
- [x] `python -m pytest -q`: 157 passed, 1 warning (from the dash library, not the project). pytest was not installed, so it ran from a temporary folder outside .venv.

## Round 2 (multi-line statements)
- [x] Every line with a real element inside a multi-line statement (list, dict, Dash component,
      call arguments, Output/Input/State of callbacks) now has its own comment; Dash components say
      what the user sees and which callback fills or reads their id. All 44 files redone, line counts
      identical to the originals, 4182 commented lines, `pytest -q`: 157 passed.
- Left without a comment on purpose: closing brackets (with only a CSS class), the second half of a
  long text, lines inside SQL strings or docstrings, lines ending with a backslash.
