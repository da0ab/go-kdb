#!/usr/bin/env python3
"""
Читает input.txt с блоками вида:

Сайт site.ru
sftp
сервер 10.111.0.11 (IP доступен только внутри VPN)
пользователь sftp-login
пароль sftp-password

БД mysql + PhpMyAdmin
http://pma.site.ru (домен только внутри VPN)
сервер БД 22.222.0.22 порт 3333
База данных mysql-name
пользователь mysql-login
пароль mysql-password

админка
логин cms-login
пароль cms-password
-----
Сайт site2.ru
...

Генерирует ДВЕ базы:
  1. output-kdbx3.kdbx — из шаблона blank_kdbx3.kdbx (KDBX 3.1, для KeePassXC 2.0.3);
  2. output-kdbx4.kdbx — новая база KDBX 4 (для Jaiba / KeePassXC 2.7.4).

Дубликаты (группа + title) пропускаются в каждой базе отдельно.
"""

import os
import re
import shutil
import sys
from getpass import getpass

from pykeepass import PyKeePass, create_database

# --- Настройки ---
INPUT_FILE = "input.txt"
OUTPUT_KDBX3 = "output-kdbx3.kdbx"   # из шаблона KDBX 3.1
OUTPUT_KDBX4 = "output-kdbx4.kdbx"   # новая KDBX 4
BLANK_KDBX3 = "blank_kdbx3.kdbx"     # пустая база KDBX 3.1 (шаблон)

SITE_RE = re.compile(r"(?im)^\s*сайт\s+([\w.-]+)\s*$")
SEPARATOR_RE = re.compile(r"(?m)^\s*-{3,}\s*$")


def split_blocks(text: str) -> list[str]:
    parts = SEPARATOR_RE.split(text)
    return [p for p in parts if p.strip()]


def parse_block(block: str) -> tuple[str, dict]:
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
        low = ln.lower()

        if low == "sftp":
            i += 1
            while i < len(lines) and not lines[i].lower().startswith(("бд mysql", "админка")):
                sub = lines[i]
                slow = sub.lower()
                if slow.startswith("сервер") and "порт" not in slow:
                    m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", sub)
                    if m:
                        result["sftp"]["url"] = m.group(1)
                    paren = re.search(r"\((.*?)\)", sub)
                    if paren:
                        result["sftp"]["description"] = f"({paren.group(1)})"
                elif slow.startswith("пользователь"):
                    parts = sub.split(None, 1)
                    result["sftp"]["login"] = parts[1] if len(parts) > 1 else ""
                elif slow.startswith("пароль"):
                    parts = sub.split(None, 1)
                    result["sftp"]["password"] = parts[1] if len(parts) > 1 else ""
                i += 1
            continue

        if low.startswith("бд mysql"):
            i += 1
            while i < len(lines) and not lines[i].lower().startswith("админка"):
                sub = lines[i]
                slow = sub.lower()
                if slow.startswith("http"):
                    result["baza"]["description"] = sub
                elif slow.startswith("сервер бд"):
                    m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", sub)
                    if m:
                        result["baza"]["url"] = m.group(1)
                elif slow.startswith("база данных"):
                    parts = sub.split(None, 2)
                    db_name = parts[-1] if len(parts) > 2 else ""
                    if db_name:
                        result["baza"]["description"] = (
                            f"{result['baza']['description']}\nБаза данных: {db_name}".strip()
                        )
                elif slow.startswith("пользователь"):
                    parts = sub.split(None, 1)
                    result["baza"]["login"] = parts[1] if len(parts) > 1 else ""
                elif slow.startswith("пароль"):
                    parts = sub.split(None, 1)
                    result["baza"]["password"] = parts[1] if len(parts) > 1 else ""
                i += 1
            continue

        if low == "админка":
            i += 1
            while i < len(lines):
                sub = lines[i]
                slow = sub.lower()
                if slow.startswith("логин"):
                    parts = sub.split(None, 1)
                    result["cms"]["login"] = parts[1] if len(parts) > 1 else ""
                elif slow.startswith("пароль"):
                    parts = sub.split(None, 1)
                    result["cms"]["password"] = parts[1] if len(parts) > 1 else ""
                i += 1
            continue

        i += 1

    return site, result


def get_or_create_group(kp: PyKeePass, name: str):
    existing = kp.find_groups(name=name, first=True)
    if existing:
        return existing
    return kp.add_group(kp.root_group, name)


def entry_exists(kp: PyKeePass, group, title: str) -> bool:
    return kp.find_entries(title=title, group=group, first=True) is not None


def strip_header_hash(kp: PyKeePass) -> None:
    try:
        meta = kp.kdbx.body.payload.xml.find('Meta')
        if meta is not None:
            hh = meta.find('HeaderHash')
            if hh is not None:
                meta.remove(hh)
    except Exception:
        pass


def populate(kp: PyKeePass, blocks: list[str]) -> tuple[int, int, list[str]]:
    """Добавляет записи из blocks в kp. Возвращает (added, skipped, sites)."""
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

    return total_added, total_skipped, processed_sites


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

    # --- 1. База KDBX 3.1 из шаблона ---
    print("\n=== KDBX 3.1 (шаблон) ===")
    if os.path.exists(OUTPUT_KDBX3):
        kp3 = PyKeePass(OUTPUT_KDBX3, password=master_password)
        print(f"Открыта существующая база: {OUTPUT_KDBX3}")
    else:
        if not os.path.exists(BLANK_KDBX3):
            print(f"Не найден шаблон KDBX3: {BLANK_KDBX3}")
            return 1
        shutil.copy(BLANK_KDBX3, OUTPUT_KDBX3)
        kp3 = PyKeePass(OUTPUT_KDBX3, password=master_password)
        print(f"Создана база KDBX3 из шаблона: {OUTPUT_KDBX3}")

    a3, s3, sites3 = populate(kp3, blocks)
    strip_header_hash(kp3)
    kp3.save()
    print(f"KDBX3: добавлено {a3}, пропущено {s3}, сайты: {', '.join(sites3) or '—'}")

    # --- 2. Новая база KDBX 4 ---
    print("\n=== KDBX 4 (новая) ===")
    if os.path.exists(OUTPUT_KDBX4):
        kp4 = PyKeePass(OUTPUT_KDBX4, password=master_password)
        print(f"Открыта существующая база: {OUTPUT_KDBX4}")
    else:
        kp4 = create_database(OUTPUT_KDBX4, password=master_password)
        print(f"Создана новая база: {OUTPUT_KDBX4}")

    a4, s4, sites4 = populate(kp4, blocks)
    kp4.save()
    print(f"KDBX4: добавлено {a4}, пропущено {s4}, сайты: {', '.join(sites4) or '—'}")

    print(f"\nГотово.\n  KDBX3: {OUTPUT_KDBX3}\n  KDBX4: {OUTPUT_KDBX4}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
