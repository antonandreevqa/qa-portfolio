"""Проверка bugs.json сессии по правилам тикета (docs/data.md, schema/bug.example.json).

  python3 scripts/validate_bugs.py sessions/<id> [--no-files]

Печатает по строке на ошибку: «SL-001: поле …». Код 0 — ошибок нет, 1 — есть, 2 — нет bugs.json.
--no-files — не проверять, что файлы из evidence лежат в папке сессии (например, на другой машине).
Только стандартная библиотека: работает и на Windows, и в CI.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BETA = Path(__file__).resolve().parent.parent
SEVERITY = ("blocker", "major", "minor", "trivial", "note")
ID_RE = re.compile(r"^SL-\d{3,}$")
REVIEWS = ("sonnet_log", "opus_draft", "grok", "luna", "neon")
TEXT = ("title", "expected", "actual")


def aspects():
    return {a["id"] for a in json.loads((BETA / "aspects.json").read_text(encoding="utf-8"))}


def validate(bugs, known_aspects, session_dir: Path | None = None):
    errors = []
    if not isinstance(bugs, list):
        return ["bugs.json: ожидается массив тикетов"]
    seen = set()
    for n, b in enumerate(bugs, 1):
        bid = b.get("id") if isinstance(b, dict) else None
        tag = bid or "#{0}".format(n)
        if not isinstance(b, dict):
            errors.append("{0}: тикет не объект".format(tag))
            continue
        err = lambda msg: errors.append("{0}: {1}".format(tag, msg))  # noqa: E731
        if not isinstance(bid, str) or not ID_RE.match(bid):
            err("id вида SL-001")
        elif bid in seen:
            err("id повторяется")
        seen.add(bid)
        if b.get("aspect") not in known_aspects:
            err("aspect не из aspects.json: {0!r}".format(b.get("aspect")))
        if b.get("severity") not in SEVERITY:
            err("severity из {0}".format(", ".join(SEVERITY)))
        for key in TEXT:
            if not isinstance(b.get(key), str) or not b[key].strip():
                err("{0} — непустая строка".format(key))
        if b.get("expected") and b.get("expected") == b.get("actual"):
            err("expected и actual совпадают")
        steps = b.get("steps")
        if not isinstance(steps, list) or not steps or not all(isinstance(s, str) and s.strip() for s in steps):
            err("steps — непустой массив строк")
        if not isinstance(b.get("anton_yes"), bool):
            err("anton_yes — boolean (строка \"yes\" не считается)")
        ev = b.get("evidence", [])
        if not isinstance(ev, list) or not all(isinstance(x, str) for x in ev):
            err("evidence — массив путей")
        elif session_dir is not None:
            for x in ev:
                p = Path(x)
                if p.is_absolute() or ".." in p.parts:
                    err("evidence {0}: путь относительно папки сессии".format(x))
                elif not (session_dir / p).exists():
                    err("evidence {0}: файла нет".format(x))
        if not isinstance(b.get("regression_of", ""), str):
            err("regression_of — строка")
        reviews = b.get("reviews", {})
        if not isinstance(reviews, dict) or set(reviews) - set(REVIEWS):
            err("reviews — объект с ключами {0}".format(", ".join(REVIEWS)))
        if b.get("anton_yes") is True and isinstance(reviews, dict) and not (reviews.get("luna") or "").strip():
            err("anton_yes без прохода ворот (reviews.luna пусто)")
    return errors


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--no-files", action="store_true")
    args = ap.parse_args(argv)
    sd = Path(args.session)
    path = sd / "bugs.json"
    if not path.exists():
        print("нет", path)
        return 2
    errors = validate(json.loads(path.read_text(encoding="utf-8")), aspects(), None if args.no_files else sd)
    for e in errors:
        print(e)
    print("ok" if not errors else "ошибок: {0}".format(len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
