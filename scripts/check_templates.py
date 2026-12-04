"""Compile every Jinja2 template to catch syntax errors (no Flask needed). Run: python scripts/check_templates.py"""
import os
import sys

from jinja2 import Environment, FileSystemLoader

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "templates")
env = Environment(loader=FileSystemLoader(ROOT))
env.filters.update({"result_for": lambda *a: "", "notification_text": lambda *a: ""})
errors = 0
count = 0
for base, _, files in os.walk(ROOT):
    for name in files:
        rel = os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")
        try:
            env.get_template(rel)
            count += 1
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print("FAIL", rel, exc)
print(f"{count} templates compiled, {errors} errors")
sys.exit(1 if errors else 0)
