#!/usr/bin/env python3
"""
Читает input.txt с блоками вида:

Сайт site.ru
sftp
сервер 10.111.0.11 
пользователь sftp-login
пароль sftp-password

БД mysql + PhpMyAdmin
http://pma.site.ru 
сервер БД 22.222.0.22 порт 3333
База данных mysql-name
пользователь mysql-login
пароль mysql-password

админка
логин cms-login
пароль cms-password
-----
Сайт site2.ru
sftp
...

Блоки разделяются строкой из >=3 дефисов (-----).
Если разделителя нет — весь файл считается одним блоком.

Добавляет записи в KDBX:
  - файла нет → создаёт новую базу;
  - файл есть → открывает и дополняет;
  - дубликаты (группа + title) пропускаются.
"""

import os
import re
import sys
from getpass import getpass

from pykeepass import PyKeePass, create_database

# --- Настройки ---
INPUT_FILE = "input.txt"
OUTPUT_KDBX = "output.kdbx"

# Строка "Сайт <домен>" (любой адрес: буквы, цифры, ., -, _)
SITE_RE = re.compile(r"(?im)^\s*сайт\s+([\w.-]+)\s*$")

# Разделитель блоков: строка из >=3 дефисов (возможно с пробелами вокруг)
SEPARATOR_RE = re.compile(r"(?m)^\s*-{3,}\s*$")


def split_blocks(text: str) -> list[str]:
    """Разбивает текст на блоки по разделителю -----."""
    parts = SEPARATOR_RE.split(text)
    return [p for p in parts if p.strip()]


def parse_block(block: str) -> tuple[str, dict]:
    """Возвращает (имя_сайта, данные sftp/baza/cms) для одного блока."""
    result = {
        "sftp": {"login": "", "password": "", "url": "", "description": ""},
        "baza": {"login": "", "password": "", "url": "", "description": ""},
        "cms":  {"login": "", "password": "", "url": "", "description": ""},
    }

    site = "UNKNOWN"
    m = SITE_RE.search(block)
    if m:
        site = m.group(1)

    lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
    i = 0
    while i < len(lines):
        ln = lines[i]

        # --- SFTP ---
        if ln.lower() == "sftp":
            i += 1
            while i < len(lines) and not lines[i].lower().startswith(("бд mysql", "админка")):
                sub = lines[i]
                if sub.lower().startswith("сервер") and "порт" not in sub.lower():
                    m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", sub)
                    if m:
                        result["sftp"]["url"] = m.group(1)
                    paren = re.search(r"\((.*?)\)", sub)
                    if paren:
                        result["sftp"]["description"] = f"({paren.group(1)})"
                elif sub.lower().startswith("пользователь"):
                    result["sftp"]["login"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                elif sub.lower().startswith("пароль"):
                    result["sftp"]["password"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                i += 1
            continue

        # --- БД mysql ---
        if ln.lower().startswith("бд mysql"):
            i += 1
            while i < len(lines) and not lines[i].lower().startswith("админка"):
                sub = lines[i]
                if sub.lower().startswith("http"):
                    result["baza"]["description"] = sub
                elif sub.lower().startswith("сервер бд"):
                    m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", sub)
                    if m:
                        result["baza"]["url"] = m.group(1)
                elif sub.lower().startswith("база данных"):
                    result["baza"]["login"] = sub.split(None, 2)[-1] if len(sub.split(None, 2)) > 2 else ""
                elif sub.lower().startswith("пользователь"):
                    result["baza"]["login"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                elif sub.lower().startswith("пароль"):
                    result["baza"]["password"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                i += 1
            continue

        # --- Админка ---
        if ln.lower() == "админка":
            i += 1
            while i < len(lines):
                sub = lines[i]
                if sub.lower().startswith("логин"):
                    result["cms"]["login"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                elif sub.lower().startswith("пароль"):
                    result["cms"]["password"] = sub.split(None, 1)[1] if len(sub.split(None, 1)) > 1 else ""
                i += 1
            continue

        i += 1

    return site, result


def get_or_create_group(kp: PyKeePass, name: str):
    """Ищет группу по имени, создаёт если нет."""
    existing = kp.find_groups(name=name, first=True)
    if existing:
        return existing
    return kp.add_group(kp.root_group, name)


def entry_exists(kp: PyKeePass, group, title: str) -> bool:
    """Есть ли запись с данным title в данной группе."""
    return kp.find_entries(title=title, group=group, first=True) is not None


def main() -> int:
    if not os.path.exists(INPUT_FILE):
        print(f"Файл {INPUT_FILE} не найден.")
        return 1

    with open(INPUT_FILE, encoding="utf-8") as f:
        text = f.read()

    blocks = split_blocks(text)
    if not blocks:
        print("Не найдено ни одного блока.")
        return 1

    master_password = getpass("Мастер-пароль KDBX: ")
    if not master_password:
        print("Пустой пароль недопустим.")
        return 1

    if os.path.exists(OUTPUT_KDBX):
        kp = PyKeePass(OUTPUT_KDBX, password=master_password)
        print(f"Открыта существующая база: {OUTPUT_KDBX}")
    else:
        kp = create_database(OUTPUT_KDBX, password=master_password)
        print(f"Создана новая база: {OUTPUT_KDBX}")

    total_added = 0
    total_skipped = 0
    processed_sites = []

    for block in blocks:
        site, data = parse_block(block)
        if site == "UNKNOWN":
            print("Пропущен блок без строки 'Сайт ...'")
            continue
        processed_sites.append(site)

        records = []
        for key, title in [("sftp", "sftp"), ("baza", "baza"), ("cms", "cms")]:
            d = data[key]
            if not (d["login"] or d["password"] or d["url"]):
                continue
            records.append({
                "group": site,
                "title": title,
                "login": d["login"],
                "password": d["password"],
                "url": d["url"],
                "description": d["description"],
            })

        if not records:
            print(f"[{site}] нет данных — пропуск")
            continue

        group = get_or_create_group(kp, site)

        for r in records:
            if entry_exists(kp, group, r["title"]):
                print(f"Пропущено (уже есть): [{site}] {r['title']}")
                total_skipped += 1
                continue
            kp.add_entry(
                destination_group=group,
                title=r["title"],
                username=r["login"],
                password=r["password"],
                url=r["url"],
                notes=r["description"],
            )
            print(f"Добавлено: [{site}] {r['title']}")
            total_added += 1

    kp.save()
    print(f"\nОбработано сайтов: {', '.join(processed_sites) or '—'}")
    print(f"Добавлено: {total_added}, пропущено дубликатов: {total_skipped}")
    print(f"База сохранена: {OUTPUT_KDBX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
