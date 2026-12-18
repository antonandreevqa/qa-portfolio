[English](../architecture.md) · **Русский**

[← Sublustrum beta toolkit](../../README.ru.md)

# Архитектура

## Цель и границы

Тикет из этого стенда должна суметь проверить техническая команда студии без тестировщика рядом. По каждой заявленной проблеме он даёт:

- что видел игрок: видеоклип со звуком и экранными счётчиками;
- что в ту же секунду делали игра и железо: каждый кадр, каждый поток CPU, загрузка GPU, температуры;
- где игрок отметил проблему: F12 плюс заметка свободным текстом;
- какое сохранение её воспроизводит;
- что игра записала в лог в этот момент.

Игра — сборка Unity IL2CPP без отладочной консоли и без подключения профайлера. Всё наблюдение внешнее: события вывода кадров, счётчики ОС, трассы ETW, Unity `Player.log` и файлы сохранений.

## Этапы

| Этап | Windows | Linux (Framework 16) | Результат |
|---|---|---|---|
| 0. Подготовка | `Get-Playtest.ps1`, `Start-Session.ps1`, `Snapshot-System.ps1 -Phase start`, `self_check.py` | `linux_steam.py`, `linux_session.py start`, `self_check.py` | `session.json`, `system-start.json`, build id |
| 1. Сессия | PresentMon (F10), `cpu_overlay.py`, `proc_mon.py`, `log_tail.py`, `save_watch.py`, `audio_loopback.py`, ffmpeg `ddagrab` | MangoHud (F10), `linux_sensors.py`, gpu-screen-recorder | кадры, датчики, видео, звук, снимки сохранений, метки F12 |
| 2. Сбор | `Collect-Session.ps1` → `redact_log.py`, `Snapshot-System.ps1 -Phase stop` | `linux_session.py stop` (тот же `redact_log.py`) | `logs/redacted`, `capture.json`, `system-stop.json` |
| 3. Разбор | `hitches.py`, `audio_hitch.py`, `cut_marks.py`, `review_page.py` | `hitches.py`, `cut_marks.py` | `hitches.json`, клипы, `review.html` |
| 4. Изоляция | `bench_run.py` / `bench_all.py` → `bench.py` → `bench_report.py` + `etl_stacks`, `bench_reps.py` | `linux_smoke.py` (тот же сценарий, без трасс) | таблица вариантов, стеки зависших кадров |
| 5. Тикет | `bugs.json`, `validate_bugs.py`, цепочка ревью | так же | подписанный тикет |
| 6. Отчёт | `build_report.py` | `build_report.py` | HTML-отчёт |
| Смоук сборки | части в `bench_run.py` | `linux_smoke.py run` | `result.json`, PASS / WARN / FAIL |

Общий код: `frames.py` (правило заикания, загрузка кадров и из PresentMon, и из MangoHud), `redact_log.py`, `build_report.py`, `cut_marks.py`, `hwmon.py`.

## Ход сессии на Windows

| Шаг | Кто | Что происходит |
|---|---|---|
| 1. Открытие | тестировщик | `Get-Playtest` подтверждает build id, `Start-Session` создаёт папку сессии; проверяется свободное место на диске (видео нужно ≥ 30 ГБ) |
| 2. До запуска | автоматика | стартует `save_watch.py`: первый снимок — состояние сохранений до сессии |
| 3. Запуск | автоматика | `steam://rungameid/…`, ожидание процесса игры |
| 4. Готовность | тестировщик (режим экрана «Окно без рамок» на весь экран) | По порядку: запись PresentMon (F10) → оверлей CPU → loopback звука → ffmpeg. Запись считается начатой, когда в файле прогресса ffmpeg появляется первый кадр; тогда сохраняются нулевая точка (`clock.json`) и PID всех процессов записи (`procs.json`) |
| 5. Игра | тестировщик | F12 на проблеме (игра продолжает идти), заметка — когда удобно |
| 6. Остановка | автоматика | F10, последний снимок сохранений, остановка оверлея, звука и ffmpeg; ремукс видео; копирование логов кадров и скриншотов F12 этой сессии в папку сессии; `Collect-Session` |
| 7. Разбор | автоматика | `cut_marks.py`, `hitches.py`, `audio_hitch.py`, `review_page.py` |
| 8. Разбор глазами | тестировщик | `review.html`: заметки к каждой метке, дополнительные метки, перенос в черновик тикета |
| 9. Тикет | тестировщик + ревьюеры | черновик, ревью, подпись |

Сессия `01-cold-start` заодно замеряет цену записи (см. [методы](methods.md#цена-записи)). В `09-performance` ffmpeg не запускается.

## Ход сессии на Linux

1. `linux_steam.py`: прочитать build id, проверить питание от сети, включить профиль питания `performance`.
2. `linux_session.py start --charter …`: папка сессии, датчики, запись экрана и звука.
3. Тестировщик запускает плейтест в Steam, в меню включает логирование MangoHud (F10), играет по чартеру и жмёт F12 на проблемах.
4. В меню: F10, выход, затем `linux_session.py stop` собирает логи, кадры MangoHud, скриншоты и журнал ядра.
5. `hitches.py`, `cut_marks.py`, `build_report.py`.

## Соответствие платформ

| Что | Windows | Linux |
|---|---|---|
| Экранные счётчики | оверлей PresentMon + `cpu_overlay.py` (отдельные окна) | MangoHud внутри игры (слой Vulkan поверх DXVK) |
| Каждый кадр | PresentMon, F10 | MangoHud, F10, перевод в столбцы PresentMon |
| Метка бага | скриншот Steam (F12) | скриншот Steam (F12) |
| Видео | ffmpeg `ddagrab`, звук отдельно | gpu-screen-recorder: захват KMS, AV1 (VAAPI), звук в том же файле |
| Датчики | LibreHardwareMonitor, PresentMon | `linux_sensors.py` (sysfs, без root) |
| Лог Unity | `AppData\LocalLow` | `Player.log` в префиксе Proton |
| Система до и после | `Snapshot-System.ps1` + журналы событий Windows | PlayerPrefs из `user.reg`, питание, планировщик, Proton, `journalctl -p warning` |
| Скриншот для автоматики | ffmpeg `ddagrab` | gpu-screen-recorder в PNG, запасной вариант — spectacle |
| Ввод для автоматики | SendInput | ydotool через системную службу `ydotoold` |

Оверлей MangoHud рисуется в кадре игры, поэтому его цена входит в замер. В `09-performance` оверлей скрыт, а лог продолжает писаться. У MangoHud нет покадровой занятости CPU/GPU, поэтому причина заикания на Linux — `unknown`.

На Framework процессор и встроенная видеокарта делят один бюджет мощности. Цифры, снятые от батареи или в `power-saver`, несравнимы, поэтому сессии и смоук-прогоны разрешены только от сети и в `performance`.

## Что пробовали и отбросили

| Инструмент | Почему нет |
|---|---|
| RTSS / MSI Afterburner | Рисуют внутри кадра игры: заикание на видео могло бы оказаться ценой счётчика |
| Intel Arc Control | Тяжёлый, считает кадры по-своему |
| Консольный PresentMon рядом с приложением PresentMon | Конфликтующие сессии ETW |
| HWiNFO64 | Работает с повышенными правами, поэтому UIPI не даёт автоматизировать его окно; телеметрия GPU и так есть в PresentMon |
| «Стерео микшер» для звука | Недоступен на USB-выходе; вместо него используется WASAPI loopback |

## Смоук сборки

Короткий автоматический цикл для нового build id: восстановить сохранение → запуск → пропуск заставки → «Продолжить» → проверка, что загрузилось нужное место (эталонный кадр) → замер still / pan / walk → вердикт относительно эталона. См. [методы](methods.md#смоук-тест-сборки) и [скрипты](scripts.md#linux_smokepy).
