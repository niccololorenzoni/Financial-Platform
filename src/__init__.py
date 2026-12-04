"""
Core package of the platform. Everything that is not a launcher (main.py, desktop.py, manage.py)
lives here.

DEPENDENCY RULE (one direction only):
    ui / modules  ->  data.service  ->  data.repository / providers  ->  config
    analytics is "pure": it receives pandas tables and returns results.
A lower layer must never import from a higher one (e.g. analytics never imports ui).
"""
