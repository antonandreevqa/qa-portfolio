# -*- coding: utf-8 -*-
"""Снимает из Unity Player.log имя пользователя, имя компьютера, SteamID и почту.

Секреты в файл статистики не пишет — только счётчики.
"""
from __future__ import print_function

import argparse
import json
import re
import sys

STEAM64 = re.compile(r"7656119\d{10}")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
WIN_USER_PATH = re.compile(r"(?i)([A-Za-z]:\\Users\\)[^\\/\r\n]+")
UNIX_USER_PATH = re.compile(r"(/(?:Users|home)/)[^/\r\n]+")


def _word_sub(text, needle, replacement, min_len):
    if not needle or len(needle) < min_len:
        return text, 0
    pattern = re.compile(r"(?i)(?<!\w)" + re.escape(needle) + r"(?!\w)")
    new, n = pattern.subn(replacement, text)
    return new, n


def redact_text(text, user, computer):
    stats = {
        "user_path": 0,
        "unix_user_path": 0,
        "username": 0,
        "computername": 0,
        "steamid64": 0,
        "email": 0,
    }

    def win_sub(match):
        stats["user_path"] += 1
        return match.group(1) + "<user>"

    def unix_sub(match):
        stats["unix_user_path"] += 1
        return match.group(1) + "<user>"

    text = WIN_USER_PATH.sub(win_sub, text)
    text = UNIX_USER_PATH.sub(unix_sub, text)
    text, stats["username"] = _word_sub(text, user or "", "<user>", 3)
    text, stats["computername"] = _word_sub(text, computer or "", "<pc>", 4)

    def steam_sub(_match):
        stats["steamid64"] += 1
        return "<steamid>"

    def email_sub(_match):
        stats["email"] += 1
        return "<email>"

    text = STEAM64.sub(steam_sub, text)
    text = EMAIL.sub(email_sub, text)
    return text, stats


def redact_file(src, dst, user, computer):
    total = {
        "user_path": 0,
        "unix_user_path": 0,
        "username": 0,
        "computername": 0,
        "steamid64": 0,
        "email": 0,
        "lines": 0,
    }
    with open(src, "r", encoding="utf-8", errors="replace") as inp, open(
        dst, "w", encoding="utf-8", newline="\n"
    ) as out:
        for line in inp:
            total["lines"] += 1
            red, stats = redact_text(line, user, computer)
            for key in stats:
                total[key] += stats[key]
            out.write(red)
    return total


def main(argv):
    parser = argparse.ArgumentParser(description="Редакция Unity Player.log")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--stats", required=True)
    parser.add_argument("--user", default="")
    parser.add_argument("--computer", default="")
    args = parser.parse_args(argv)
    stats = redact_file(args.input, args.output, args.user, args.computer)
    with open(args.stats, "w", encoding="utf-8") as handle:
        json.dump(stats, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(
        "redacted lines={lines} paths={user_path} steamid={steamid64} email={email}".format(
            **stats
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
