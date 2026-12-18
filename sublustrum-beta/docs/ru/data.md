[English](../data.md) · **Русский**

[← Sublustrum beta toolkit](../../README.ru.md)

# Данные

## Одна шкала времени

| Источник | Как получается настенное время | Точность |
|---|---|---|
| PresentMon | начало записи из имени файла (`YYMMDD-HHMMSS`) + `TimeInSeconds` кадра | сдвиг всего файла — до 1 с; внутри файла — микросекунды |
| Видео | `started_at` = момент, когда в `progress.txt` впервые появляется `frame>0`, минус `out_time_us` | десятки миллисекунд |
| Звук | `started_at` при открытии потока, позиция = сэмплы / 48 000. Если звука нет дольше 200 мс, пишется тишина, чтобы файл не отставал от часов | десятки миллисекунд |
| Потоки CPU | метка времени каждой строки | шаг сэмплирования 0.5 с |
| LibreHardwareMonitor | метка времени каждой строки | 1 с |
| Метка F12 | `LastWriteTime` скриншота | миллисекунды |
| Текстовая заметка | время прихода заметки | 10–40 с после события |
| Сохранения | время снимка | примерно 3 с после записи игрой (опрос раз в 1 с + 2 с тишины) |

Окна клипов: для F12 от −30 до +10 с, для текстовой заметки от −60 до 0 с.

На Linux начало лога MangoHud берётся из имени файла (`YYYY-MM-DD_HH-MM-SS`, до 1 с) плюс время `elapsed` каждого кадра в наносекундах. Время начала файлов известно только с точностью до секунды, поэтому на обеих платформах фазы замера обрезаются на 1 с с каждого края.

## Папка сессии `sessions/<id>/` (не в git)

```
session.json           параметры сессии и железо (без имени компьютера и пользователя)
bugs.json              тикеты по schema/bug.example.json
capture.json           собранные логи, счётчики очистки
review.html            страница разбора
logs/raw/              сырой Player.log, только локально
logs/redacted/         лог без путей пользователя, SteamID и e-mail
shots/f12-HHMMSS.jpg   скриншоты F12
saves/index.jsonl      журнал снимков сохранений
saves/HHMMSS/          полный набор файлов сохранений на этот момент
video/clock.json       пути к видео и звуку, нулевая точка видео, PID ffmpeg
video/procs.json       PID процессов записи, эталонные окна
video/marks.jsonl      метки {source, wall, shot, text}
video/pmcap-*.csv      кадры PresentMon
video/cpu-threads.csv  64 потока: максимум / среднее / выше 90 % / самый занятый поток, Tctl, максимум по CCD
video/proc.csv         процесс игры: CPU, память, page faults, диск, VRAM (игры и всей карты)
video/threads.csv      8 самых занятых потоков игры по именам, главный поток помечен
video/bg.csv           фоновые процессы выше 1 % ядра, каждые 5 с
video/logtimes.csv     настенное время строк Player.log (номера строк, звуки, исключения)
system-start.json, system-stop.json   настройки игры и состояние системы; события Windows
bench/<variant>/       phases.jsonl, pmcap, repN.etl, repN.stacks*.csv; bench/report.md
video/hitches.json     события-заикания и сводка
video/audio_hitch.json заикания против начал звуков
video/clips/mNN.mkv        клип: копия видеопотока от ключевого кадра, звук в PCM
video/clips/mNN.pmcap.csv  кадры за окно метки, со столбцом WallTime
video/clips/mNN.cpu.csv    потоки CPU за окно метки
video/clips/index.json     окна, сводки по кадрам и потокам, ссылка на снимок сохранения
```

Вне репозитория (на отдельном диске с данными): полное видео, `audio.pcm` + `audio.json`, лог прогресса ffmpeg и `review.mp4`.

### Объёмы (одна сессия на 55 минут)

| Что | Размер |
|---|---|
| Видео, H.264 на 30 fps (первые сессии) | ~0.8 ГБ/ч; нынешний AV1 до 144 fps больше |
| Звук, PCM | ~0.7 ГБ/ч |
| Кадры PresentMon | ~0.2 ГБ/ч |
| `review.mp4` | ~0.9 ГБ/ч |

### Что идёт в тикет

- клип `video/clips/mNN.mkv`;
- `mNN.pmcap.csv` и `mNN.cpu.csv`;
- скриншот `shots/f12-….jpg`;
- снимок сохранения `saves/HHMMSS/`, сделанный до метки;
- нужные строки из `logs/redacted`.

Полное видео к тикету не прикладывается.

### Отличия на Linux

```
video/mangohud-*.csv          исходный лог MangoHud
video/pmcap-mangohud-*.csv    тот же лог в столбцах PresentMon: TimeInSeconds, MsBetweenPresents, FPS,
                              + cpu_load, gpu_load, cpu_temp, gpu_temp, gpu_core_clock, gpu_power, cpu_power,
                                gpu_vram_used, ram_used, swap_used, process_rss (что есть в логе)
hw.jsonl, hw_summary.json     сэмплы linux_sensors.py и их сводка
system-stop.json              + journalctl -p warning за сессию, с флагами (amdgpu reset, page fault, OOM, coredump)
screen.mkv                    видео AV1 + звук Opus, ~0.5–1 ГБ/ч, вне репозитория
```

### Смоук-прогон: `sessions/smoke-<YYYYMMDD-HHMMSS>/`

```
result.json      build id, питание, GPU, экран, сохранение, время шагов (процесс, меню, загрузка),
                 сходство с эталоном загруженного места, фазы still/pan/walk из frames.window_stats
                 (fps, low1_fps, p99_ms, max_ms, hitches_per_min), исключения из лога,
                 вердикт с причинами, ссылка на эталон
phases.jsonl     {rep, phase, start, end}
shot-menu.png, shot-loaded.png, shot-end.png   кадры шагов; shot-*-fail.png при неудаче
video/           лог MangoHud и его копия в столбцах PresentMon
logs/Player.log  очищенный лог прогона
```

В `sessions/smoke-ref/` лежат `ref-menu.png`, `ref-loaded.png`, `saves/<name>/` и `baseline-<name>.json`.

## Тикет: `bugs.json`

Массив объектов, как в [schema/bug.example.json](../../schema/bug.example.json).

| Поле | Тип | Правило |
|---|---|---|
| `id` | строка | от `SL-001` и дальше, сквозная нумерация на всю бету |
| `aspect` | строка | id из [aspects.json](../../aspects.json) |
| `title` | строка | непустая |
| `severity` | строка | `blocker`, `major`, `minor`, `trivial`, `note` |
| `build`, `language`, `preset`, `dlss`, `resolution`, `audio_out` | строки | условия прогона |
| `steps` | массив строк | первый шаг называет язык, пресет, апскейлер, разрешение, звук |
| `expected`, `actual` | строки | отдельно, должны различаться |
| `evidence` | массив | пути относительно папки сессии; файлы должны существовать |
| `regression_of` | строка | пустая или пункт из [00-regressions](../../charters/ru/00-regressions.md) |
| `anton_yes` | булево | подпись человека; засчитывается только булево `true`, строка `"yes"` — нет |
| `reviews` | объект | результаты проходов ревью: события лога, черновик, «баг или так задумано», финальное ревью (gate), чтение длинного лога. Подпись без финального ревью отклоняется |

## Чартеры и аспекты

11 файлов в [charters/](../../charters/ru/): `00-regressions` сопоставляет объявленные студией исправления с чартерами, это не сессия; `01-cold-start` … `10-stability` — сессии. [aspects.json](../../aspects.json) связывает 13 аспектов покрытия с чартерами.
