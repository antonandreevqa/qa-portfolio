# -*- coding: utf-8 -*-
"""HTML-отчёт сессии из session.json, bugs.json и capture.json.

Цифры и формулировки берутся только из этих файлов. Пустое поле остаётся пустым.
В секцию портфолио попадает баг с anton_yes == true (именно boolean).
"""
from __future__ import print_function

import argparse
import json
import os
import sys
from datetime import datetime
from html import escape
from pathlib import Path

SEVERITY_ORDER = ["blocker", "major", "minor", "trivial", "note"]
SEVERITY_RU = {
    "blocker": "блокер",
    "major": "серьёзный",
    "minor": "незначительный",
    "trivial": "мелочь",
    "note": "наблюдение",
}


def load_json(path, default):
    file_path = Path(path)
    if not file_path.is_file():
        return default
    with file_path.open(encoding="utf-8-sig") as handle:
        return json.load(handle)


def aspect_titles(beta_root):
    data = load_json(beta_root / "aspects.json", [])
    return {item["id"]: item.get("title") or item["id"] for item in data}


def default_out(session_dir):
    session_dir = Path(session_dir)
    if session_dir.parent.name == "sessions":
        reports = session_dir.parent.parent / "reports"
        reports.mkdir(parents=True, exist_ok=True)
        return reports / (session_dir.name + ".html")
    return session_dir / "report.html"


def is_confirmed(bug):
    return bug.get("anton_yes") is True


def warning_for(bug):
    notes = []
    if bug.get("anton_yes") == "true" or bug.get("anton_yes") == "yes":
        notes.append("anton_yes записан строкой. В портфолио попадёт только boolean true.")
    if bug.get("severity") not in SEVERITY_RU:
        notes.append("неизвестная серьёзность «{0}»".format(bug.get("severity")))
    return notes


def sort_bugs(bugs):
    def key(bug):
        severity = bug.get("severity")
        try:
            rank = SEVERITY_ORDER.index(severity)
        except ValueError:
            rank = len(SEVERITY_ORDER)
        return (rank, str(bug.get("id") or ""))

    return sorted(bugs, key=key)


def p(text):
    return escape("" if text is None else str(text), quote=True)


def paragraphs(text):
    body = "" if text is None else str(text).strip()
    if not body:
        return "<p class='empty'>не записано</p>"
    return "".join("<p>{0}</p>".format(p(part)) for part in body.splitlines() if part.strip())


def steps_html(steps):
    if not isinstance(steps, list) or not steps:
        return "<p class='empty'>шаги не записаны</p>"
    items = "".join("<li>{0}</li>".format(p(step)) for step in steps)
    return "<ol>{0}</ol>".format(items)


def bug_article(bug, titles, portfolio):
    aspect = str(bug.get("aspect") or "")
    title = titles.get(aspect, aspect or "без аспекта")
    severity = str(bug.get("severity") or "")
    warnings = warning_for(bug)
    warn_html = ""
    if warnings:
        warn_html = "<p class='warn'>{0}</p>".format(p("; ".join(warnings)))
    evidence = bug.get("evidence") if isinstance(bug.get("evidence"), list) else []
    if evidence:
        ev = "<ul>{0}</ul>".format(
            "".join("<li><code>{0}</code></li>".format(p(item)) for item in evidence)
        )
    else:
        ev = "<p class='empty'>улик в тикете нет</p>"
    reviews = bug.get("reviews") if isinstance(bug.get("reviews"), dict) else {}
    review_rows = []
    for seat in ("sonnet_log", "opus_draft", "grok", "luna", "neon"):
        value = reviews.get(seat) or ""
        if str(value).strip():
            review_rows.append(
                "<tr><th>{0}</th><td>{1}</td></tr>".format(p(seat), p(value))
            )
    review_table = ""
    if review_rows:
        review_table = "<table class='reviews'>{0}</table>".format("".join(review_rows))
    flag = "data-portfolio='1'" if portfolio else "data-draft='1'"
    regression = str(bug.get("regression_of") or "").strip()
    regression_html = ""
    if regression:
        regression_html = "<p class='meta'>Регрессия их правки: {0}</p>".format(p(regression))
    return """
<article {flag}>
  <header>
    <span class='sev sev-{sev}'>{sev_ru}</span>
    <h3>{bug_id} · {title}</h3>
  </header>
  {warn}
  <p class='meta'>{aspect_title} · {lang} · {preset} · DLSS {dlss} · {resolution} · {audio}</p>
  {regression}
  <h4>Шаги</h4>
  {steps}
  <h4>Ожидание</h4>
  {expected}
  <h4>Факт</h4>
  {actual}
  <h4>Улики</h4>
  {evidence}
  {reviews}
</article>
""".format(
        flag=flag,
        sev=p(severity or "unknown"),
        sev_ru=p(SEVERITY_RU.get(severity, severity or "без серьёзности")),
        bug_id=p(bug.get("id") or "без id"),
        title=p(bug.get("title") or "без заголовка"),
        warn=warn_html,
        aspect_title=p(title),
        lang=p(bug.get("language") or "язык не записан"),
        preset=p(bug.get("preset") or "пресет не записан"),
        dlss=p(bug.get("dlss") or "не записан"),
        resolution=p(bug.get("resolution") or "разрешение не записано"),
        audio=p(bug.get("audio_out") or "выход звука не записан"),
        regression=regression_html,
        steps=steps_html(bug.get("steps")),
        expected=paragraphs(bug.get("expected")),
        actual=paragraphs(bug.get("actual")),
        evidence=ev,
        reviews=review_table,
    )


def coverage_rows(coverage, titles):
    if not isinstance(coverage, list) or not coverage:
        return "<tr><td colspan='2'>покрытие не записано</td></tr>"
    rows = []
    for item in coverage:
        if not isinstance(item, dict):
            continue
        aspect = str(item.get("aspect") or "")
        title = item.get("title") or titles.get(aspect, aspect)
        state = str(item.get("state") or "not-run")
        rows.append(
            "<tr><td>{0}</td><td class='state-{1}'>{2}</td></tr>".format(
                p(title), p(state), p(state)
            )
        )
    return "".join(rows) or "<tr><td colspan='2'>покрытие не записано</td></tr>"


def hardware_rows(session):
    fields = [
        ("ОС", session.get("os")),
        ("Процессор", session.get("cpu")),
        ("Память, ГБ", session.get("ram_gb")),
        ("Видео", _join(session.get("gpus"))),
        ("Звуковые устройства Windows", _join(session.get("audio_devices"))),
        ("Куда слушал", session.get("audio_out")),
        ("Язык", session.get("language")),
        ("Пресет", session.get("preset")),
        ("DLSS", session.get("dlss")),
        ("Разрешение", session.get("resolution")),
        ("Build", session.get("build_id")),
        ("Чартер", session.get("charter")),
        ("Старт", session.get("started_at")),
        ("Монитор", session.get("monitor")),
        ("Модель", session.get("model_id")),
    ]
    rows = []
    for label, value in fields:
        if label in ("Монитор", "Модель") and not value:
            continue
        rows.append("<tr><th>{0}</th><td>{1}</td></tr>".format(p(label), p(value or "не записано")))
    return "".join(rows)


def _join(value):
    if isinstance(value, list):
        parts = [str(item) for item in value if str(item).strip()]
        return ", ".join(parts)
    return value


def shot_list(session_dir, report_path):
    shots = Path(session_dir) / "shots"
    if not shots.is_dir():
        return "<p class='empty'>папки shots нет</p>"
    files = [item for item in sorted(shots.iterdir()) if item.is_file() and item.name != ".gitkeep"]
    if not files:
        return "<p class='empty'>кадров нет</p>"
    base = report_path.parent
    items = []
    for item in files:
        href = p(os.path.relpath(str(item.resolve()), str(base.resolve())).replace("\\", "/"))
        items.append("<li><a href='{0}'>{1}</a></li>".format(href, p(item.name)))
    return "<ul>{0}</ul>".format("".join(items))


def capture_html(capture):
    if not capture:
        return "<p class='empty'>Collect-Session ещё не запускался</p>"
    status = str(capture.get("log_status") or "unknown")
    logs = capture.get("logs") if isinstance(capture.get("logs"), list) else []
    if not logs:
        body = "<p>Файлов лога нет. Статус: {0}</p>".format(p(status))
    else:
        rows = []
        for item in logs:
            if not isinstance(item, dict):
                continue
            rows.append(
                "<li><code>{0}</code> · {1} байт · редкакт: путей {2}, steamid {3}</li>".format(
                    p(item.get("file") or ""),
                    p(item.get("bytes") if item.get("bytes") is not None else "—"),
                    p(_stat(item, "user_path")),
                    p(_stat(item, "steamid64")),
                )
            )
        body = "<p>Статус: {0}. Конец сессии: {1}</p><ul>{2}</ul>".format(
            p(status),
            p(capture.get("ended_at") or "не записан"),
            "".join(rows),
        )
    return body


def _stat(item, key):
    stats = item.get("redact_stats")
    if isinstance(stats, dict) and key in stats:
        return stats[key]
    return "—"


def perf_html(session):
    fps = str(session.get("fps_note") or "").strip()
    hitch = str(session.get("hitch_note") or "").strip()
    if not fps and not hitch:
        return "<p class='empty'>замер не записывался: кадры в секунду скрипт не считает, файлы PresentMon лежат в папке сессии</p>"
    return paragraphs(fps) + paragraphs(hitch)


def _metric_cell(metric, key):
    value = metric.get(key)
    unit = metric.get("unit") or ""
    if value is None:
        return "—"
    if unit == "°C":
        text = "{:.1f}".format(value)
    elif unit == "МГц" or unit == "%" or unit == "байт/с":
        text = "{:.0f}".format(value)
    else:
        text = "{:.2f}".format(value)
    return "{0} {1}".format(text, unit).strip()


def hw_html(summary):
    if not isinstance(summary, dict) or not summary.get("samples"):
        return "<p class='empty'>датчики за эту сессию выборки не записали</p>"
    rows = []
    for metric in summary.get("metrics") or []:
        if not isinstance(metric, dict):
            continue
        rows.append(
            "<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td></tr>".format(
                p(metric.get("label") or metric.get("id")),
                p(_metric_cell(metric, "min")),
                p(_metric_cell(metric, "avg")),
                p(_metric_cell(metric, "max")),
            )
        )
    table = (
        "<table><tr><th>Датчик</th><th>Мин</th><th>Среднее</th><th>Макс</th></tr>{0}</table>".format(
            "".join(rows)
        )
        if rows
        else "<p class='empty'>в выборках нет известных полей</p>"
    )
    fans = []
    for fan in summary.get("fans") or []:
        if not isinstance(fan, dict):
            continue
        fans.append(
            "<li>{0}: {1}–{2} об/мин, предел {3}</li>".format(
                p(fan.get("name")),
                p(_num(fan.get("rpm_min"))),
                p(_num(fan.get("rpm_max"))),
                p(fan.get("rpm_limit") if fan.get("rpm_limit") is not None else "не сказан"),
            )
        )
    fan_html = "<ul>{0}</ul>".format("".join(fans)) if fans else ""
    charging = summary.get("battery_charging_last")
    plugged = summary.get("battery_plugged_last")
    power = ""
    if plugged is not None or charging is not None:
        power = "<p class='meta'>Блок питания: {0}. Зарядка: {1}.</p>".format(
            "подключён" if plugged else "не подключён",
            "идёт" if charging else "не идёт",
        )
    lead = "<p class='meta'>Выборок: {0}, интервал {1} мс. Кадры игры сюда не входят.</p>".format(
        p(summary.get("samples")), p(summary.get("interval_ms"))
    )
    return lead + power + table + fan_html


def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "{:.0f}".format(value)
    return "—"


def render(session, bugs, capture, titles, session_dir, report_path, hw):
    bugs = bugs if isinstance(bugs, list) else []
    confirmed = sort_bugs([bug for bug in bugs if isinstance(bug, dict) and is_confirmed(bug)])
    drafts = sort_bugs([bug for bug in bugs if isinstance(bug, dict) and not is_confirmed(bug)])
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    notes = paragraphs(session.get("notes"))
    portfolio_body = (
        "".join(bug_article(bug, titles, True) for bug in confirmed)
        or "<p class='empty'>подтверждённых тикетов нет</p>"
    )
    draft_body = (
        "".join(bug_article(bug, titles, False) for bug in drafts)
        or "<p class='empty'>черновиков нет</p>"
    )
    return """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Sublustrum {sid}</title>
<style>
  body {{ font: 15px/1.45 Georgia, "Times New Roman", serif; color: #1c1915; background: #f6f3ee; margin: 0; }}
  main {{ max-width: 820px; margin: 0 auto; padding: 32px 20px 64px; }}
  h1 {{ font-size: 28px; line-height: 1.2; margin: 0 0 8px; }}
  h2 {{ font-size: 20px; margin: 32px 0 8px; border-bottom: 1px solid #d9d2c5; padding-bottom: 4px; }}
  h3 {{ font-size: 17px; margin: 0; }}
  h4 {{ font-size: 13px; letter-spacing: 0.04em; text-transform: uppercase; margin: 14px 0 4px; color: #5c564c; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; }}
  th, td {{ text-align: left; vertical-align: top; padding: 6px 8px; border-bottom: 1px solid #e6e0d6; font: 14px/1.4 "Segoe UI", sans-serif; }}
  th {{ width: 34%; color: #5c564c; font-weight: 600; }}
  article {{ background: #fff; border: 1px solid #e0d9cc; padding: 14px 16px; margin: 12px 0; }}
  .lead, .meta, .empty {{ font: 14px/1.4 "Segoe UI", sans-serif; color: #5c564c; }}
  .warn {{ background: #fff4d6; padding: 8px 10px; font: 14px/1.4 "Segoe UI", sans-serif; }}
  .banner {{ background: #f3e2c4; padding: 10px 12px; font: 14px/1.4 "Segoe UI", sans-serif; }}
  .sev {{ font: 12px/1 "Segoe UI", sans-serif; display: inline-block; padding: 3px 6px; margin-bottom: 6px; background: #efeae2; }}
  code {{ font: 13px/1.4 Consolas, monospace; }}
  ol, ul {{ margin: 4px 0 0; padding-left: 20px; }}
  @media print {{
    body {{ background: #fff; }}
    .drafts {{ display: none; }}
    article, table {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>
<main>
  <p class="lead">Sublustrum, глава 1 · отчёт сессии · собран {generated}</p>
  <h1>{sid}</h1>
  <p class="banner">В лист для собеседования входят только тикеты с anton_yes true. Подтверждено: {confirmed}. Черновиков, которые на печать не выводятся: {drafts}.</p>
  <h2>Машина и настройки</h2>
  <table>{hardware}</table>
  <h2>Заметки сессии</h2>
  {notes}
  <h2>Производительность</h2>
  {perf}
  <h2>Датчики железа</h2>
  {hw}
  <h2>Покрытие</h2>
  <table><tr><th>Аспект</th><th>Состояние</th></tr>{coverage}</table>
  <h2>Портфолио</h2>
  {portfolio}
  <h2>Кадры</h2>
  {shots}
  <h2>Лог</h2>
  {logs}
  <section class="drafts">
    <h2>Черновики — не для портфолио</h2>
    <p class="lead">Сюда падает всё, где anton_yes не boolean true. На печать эта секция не идёт, счётчик сверху остаётся.</p>
    {draft_body}
  </section>
</main>
</body>
</html>
""".format(
        sid=p(session.get("session_id") or Path(session_dir).name),
        generated=p(generated),
        confirmed=len(confirmed),
        drafts=len(drafts),
        hardware=hardware_rows(session),
        notes=notes,
        perf=perf_html(session),
        hw=hw_html(hw),
        coverage=coverage_rows(session.get("coverage"), titles),
        portfolio=portfolio_body,
        shots=shot_list(session_dir, report_path),
        logs=capture_html(capture),
        draft_body=draft_body,
    )


def build_report(session_dir, out_path=None):
    session_dir = Path(session_dir)
    session_path = session_dir / "session.json"
    if not session_path.is_file():
        raise SystemExit("нет {0}".format(session_path))
    session = load_json(session_path, {})
    bugs = load_json(session_dir / "bugs.json", [])
    capture = load_json(session_dir / "capture.json", {})
    hw = load_json(session_dir / "hw_summary.json", {})
    if session_dir.parent.name == "sessions":
        beta_root = session_dir.parent.parent
    else:
        beta_root = session_dir
    titles = aspect_titles(beta_root)
    report_path = Path(out_path) if out_path else default_out(session_dir)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    html = render(session, bugs, capture, titles, session_dir, report_path, hw)
    report_path.write_text(html, encoding="utf-8")
    return report_path


def main(argv):
    parser = argparse.ArgumentParser(description="Собрать HTML-отчёт сессии Sublustrum")
    parser.add_argument("session_dir")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    path = build_report(args.session_dir, args.out or None)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
