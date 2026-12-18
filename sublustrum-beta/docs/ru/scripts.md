[English](../scripts.md) · **Русский**

[← Sublustrum beta toolkit](../../README.ru.md)

# Справочник скриптов

Все скрипты лежат в `scripts/`. Python 3.11+, только стандартная библиотека, если не сказано иное: `psutil` для потоков CPU, `PyAudioWPatch` для WASAPI loopback, `numpy` для анализа звука и сравнения картинок в смоуке. Docstring в начале каждого файла перечисляет все опции.

## Windows и общие

| Скрипт | Когда | Вход | Выход |
|---|---|---|---|
| `Get-Playtest.ps1` | перед сессией | библиотеки Steam, манифесты приложений | build id плейтеста (Steam мог его обновить) |
| `Start-Session.ps1` | перед сессией | чартер, язык, пресет, апскейлер, разрешение, вывод звука, build id | `sessions\<id>\session.json` (железо без имени компьютера и пользователя), пустой `bugs.json` |
| `save_watch.py` | стартует до запуска игры, работает до остановки | папка сохранений | `saves\HHMMSS\`: полный набор после каждого сохранения, которое пишет игра; `saves\index.jsonl` |
| `cpu_overlay.py` | начало записи | `psutil`, последний CSV LibreHardwareMonitor | окно с сеткой потоков 8×8 в правом верхнем углу; `video\cpu-threads.csv` каждые 0.5 с |
| `audio_loopback.py` | начало записи | устройство вывода по умолчанию (loopback) | `audio.pcm` (s16le, 48 кГц, стерео) + `audio.json` |
| ffmpeg | начало записи | рабочий стол (`ddagrab`) | `session.mkv`, `progress.txt`; нулевая точка видео в `video\clock.json` |
| `Collect-Session.ps1` → `redact_log.py` | после остановки | `Player.log` из LocalLow | `logs\raw\` (никогда не покидает машину), `logs\redacted\`, `capture.json` |
| `Snapshot-System.ps1` | старт и остановка | реестр, powercfg, журналы событий Windows | `system-start.json`, `system-stop.json`: настройки игры без идентификаторов, план питания, HAGS, игровой режим, GPU и память, события Windows без текста |
| `proc_mon.py` | стартует до запуска игры, работает до остановки | процесс игры, счётчики GPU (PDH) | `video\proc.csv`, `video\threads.csv`, `video\bg.csv` |
| `log_tail.py` | стартует до запуска игры, работает до остановки | `Player.log` по мере записи | `video\logtimes.csv`: реальное время по номеру строки, число строк со звуками и исключениями |
| `cut_marks.py` | разбор | метки, `clock.json`, кадры, потоки CPU, звук, индекс сохранений | `video\clips\mNN.mkv` (копия видеопотока, звук в PCM, без перекодирования; рассинхрон ≤ 4 мс), `mNN.pmcap.csv`, `mNN.cpu.csv`, `index.json` |
| `hitches.py` | разбор | кадры, потоки CPU, метки, `procs.json` | `video\hitches.json`: события, причины, эталонные окна |
| `audio_hitch.py` | разбор | кадры, `audio.pcm`, метки | `video\audio_hitch.json`: заикания против начал звуков |
| `review_page.py` | разбор | всё перечисленное выше | `review.mp4` (видео + звук), `review.html` |
| `bench_prefs.py` + `bench_variants.json` | бенчмарк, игра закрыта | ключ реестра PlayerPrefs | пишет вариант настроек; резервная копия и восстановление |
| `bench_run.py`, `bench_all.py` | бенчмарк | набор сохранений, варианты | запуск, меню, «Продолжить», проверка загрузки, затем `bench.py`; все варианты в порядке A/B |
| `bench.py` | бенчмарк | игра на сохранении | `bench\<variant>\phases.jsonl`, `pmcap-*.csv`, `repN.etl` |
| `bench_report.py` → `tools\etl_stacks` | после бенчмарка | `bench\*` | `repN.stacks.csv`, `repN.stacks.presents.csv`, `bench\report.md`, `report.json` |
| `bench_reps.py` | после бенчмарка | `bench\*` | таблица по повторам и фазам |
| `game_ui.py` | вызывается из bench | снимки экрана | распознавание меню по контурам, проверка загрузки по эталону |
| `build_report.py` | отчёт | `session.json`, `bugs.json`, `capture.json` | HTML-отчёт; находками в нём числятся только подписанные тикеты |
| `self_check.py` | после изменений | — | очистка лога и сборка отчёта во временной папке |
| `Install-LHM.ps1` | один раз, с повышенными правами | архив LibreHardwareMonitor, драйвер PawnIO | установка, конфиг (веб-сервер выключен), задача при входе в систему |
| `Install-WprTasks.ps1` | один раз, с повышенными правами | — | задачи планировщика, которые запускают, останавливают и отменяют WPR без UAC |
| `start_session.py`, `collect_session.py`, `hw_probe.py`, `hwmon.py` | macOS | `macmon` | датчики ноутбука в `hw.jsonl`, сводка `hw_summary.json`; `hwmon.py` также сводит датчики Linux |

## Общие модули и проверки

| Файл | Что делает |
|---|---|
| `frames.py` | Правило заикания для всех скриптов: загрузка кадров (PresentMon, и MangoHud в столбцах PresentMon), `threshold`, `rolling_hitches` (сессия), `window_stats` (фаза), `merge_events`, `phase_window`. Константы порога есть только здесь |
| `validate_bugs.py` | Правила `bugs.json`: формат и уникальность id, аспект, серьёзность, непустые шаги, expected ≠ actual, булева подпись, файлы доказательств существуют внутри сессии, нет подписи без финального ревью (gate). `python3 scripts/validate_bugs.py sessions/<id> [--no-files]`; при ошибках выход 1 |
| `tests/test_pack.py` | 18 юнит-тестов на фикстурах из `tests/make_fixtures.py` с ожидаемыми результатами в `tests/expected` |

## Linux

| Скрипт | Когда | Вход | Выход |
|---|---|---|---|
| `linux_setup.py` | один раз, Steam закрыт | — | конфиг MangoHud, папка для видео, Proton и параметры запуска плейтеста (резервные копии `*.bak-sublustrum`) |
| `linux_steam.py` | перед сессией | библиотеки Steam, `appmanifest`, `config.vdf` | build id, Proton, параметры запуска; выход 3, если плейтеста нет |
| `linux_session.py start` | перед сессией | чартер, язык, пресет, вывод звука | `session.json`, `system-start.json`, `hw.jsonl`, запись экрана, `video/clock.json` |
| `linux_session.py stop` | после сессии | префикс Proton, логи MangoHud, скриншоты Steam, journalctl | `logs/raw`, `logs/redacted`, `video/pmcap-mangohud-*.csv`, `shots/`, `video/marks.jsonl`, `system-stop.json` |
| `linux_sensors.py` | в фоне | sysfs, `/proc` | `hw.jsonl`, без root |
| `linux_smoke.py` | на каждый новый build id | `sessions/smoke-ref/` (эталоны, сохранения, базовый результат), `smoke_linux.json` | `sessions/smoke-<time>/result.json`, `shot-*.png`, кадры, лог |

### `linux_smoke.py`

| Команда | Что делает |
|---|---|
| `check` | Проверяет ydotool, gpu-screen-recorder, ffmpeg, mangohud, numpy, плейтест, папку сохранений, эталоны и питание. Ничего не запускает |
| `ref menu` / `ref loaded` | Через 3 с снимает эталонный кадр главного меню или загруженного места |
| `save NAME` | Копирует текущий набор сохранений из префикса в `smoke-ref/saves/NAME` |
| `click X Y`, `key NAME` | Проверка ввода через 3 с |
| `run [--save NAME] [--baseline] [--reps N]` | Полный прогон. `--baseline` сохраняет результат как эталон для этого сохранения |

Конфигурация (`smoke_linux.json`):

| Ключ | Значение |
|---|---|
| `continue_xy` | Точка кнопки «Продолжить» на экране |
| `continue_key` | Клавиша, которая срабатывает как «Продолжить», если меню её принимает; тогда клик не нужен |
| `menu_boxes` | Области распознавания меню, в долях экрана |
| `loaded_max_diff` | Максимальная средняя разница с эталоном загруженного места, 0–255 |
| `settle_s` | Пауза после загрузки перед замером, секунды |
| `phase_s` | Длина каждой фазы, секунды |
| `pan_px` | Полный ход мыши в фазе pan, пиксели |

## Инструменты на C#

`tools/etl_stacks` разбирает трассу `.etl` без WPA, через TraceProcessor 1.12. Сэмплы CPU со стеками и события Present лежат на одной шкале времени. Собирается .NET 8 SDK. Вызывается из `bench_report.py`.

## Коды выхода

| Код | Значение |
|---|---|
| 0 | Успех / смоук PASS |
| 1 | Шаг не удался (окно не появилось, меню не распознано) / смоук FAIL |
| 2 | Нет входных данных / смоук WARN |
| 3 | Прогон недействителен или не выполнено предусловие: нет плейтеста, нет кадров в записи, лог не найден |
