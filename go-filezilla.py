#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор filezilla.xml из текстового шаблона.

Использование:
    python build_filezilla_xml.py input.txt sitemanager.xml

Формат входного файла — блоки сайтов, разделённые строкой "-----".
Внутри блока распознаются строки по ключевым словам:
    Сайт <name>          — имя сайта
    sftp                  — маркер SFTP-секции
    сервер <host>         — хост SFTP (первый "сервер" после sftp)
    пользователь <user>   — логин SFTP (первый после sftp)
    пароль <pass>         — пароль SFTP (первый после sftp)

Остальные строки (БД, админка) игнорируются, но могут быть
сохранены в <Comments> сайта — см. флаг INCLUDE_COMMENTS.
"""

import re
import sys
import xml.etree.ElementTree as ET
from xml.dom import minidom

INCLUDE_COMMENTS = True  # сохранять ли БД/админку в <Comments>


def parse_blocks(text: str):
    """Разбить текст на блоки по строке '-----' и распарсить каждый."""
    blocks = re.split(r"^\s*-{3,}\s*$", text, flags=re.MULTILINE)
    sites = []
    for block in blocks:
        site = parse_block(block)
        if site:
            sites.append(site)
    return sites


def parse_block(block: str):
    lines = [ln.rstrip() for ln in block.splitlines()]
    site = {
        "name": None,
        "host": None,
        "port": 22,
        "user": None,
        "pass": None,
        "comments": [],
    }

    in_sftp = False
    sftp_fields_found = 0  # сколько из (host,user,pass) уже нашли в sftp-секции

    for ln in lines:
        s = ln.strip()
        if not s:
            continue

        low = s.lower()

        # Имя сайта: "Сайт site.ru"
        m = re.match(r"^сайт\s+(.+)$", s, re.IGNORECASE)
        if m and site["name"] is None:
            site["name"] = m.group(1).strip()
            continue

        # Начало SFTP-секции
        if low == "sftp" or low.startswith("sftp "):
            in_sftp = True
            sftp_fields_found = 0
            continue

        # Внутри SFTP-секции ищем сервер/пользователь/пароль
        if in_sftp:
            m = re.match(r"^сервер\s+(\S+)(?:\s+порт\s+(\d+))?", s, re.IGNORECASE)
            if m and site["host"] is None:
                site["host"] = m.group(1)
                if m.group(2):
                    site["port"] = int(m.group(2))
                sftp_fields_found += 1
                continue

            m = re.match(r"^пользователь\s+(\S+)", s, re.IGNORECASE)
            if m and site["user"] is None:
                site["user"] = m.group(1)
                sftp_fields_found += 1
                continue

            m = re.match(r"^пароль\s+(\S+)", s, re.IGNORECASE)
            if m and site["pass"] is None:
                site["pass"] = m.group(1)
                sftp_fields_found += 1
                continue

            # Если нашли все три поля — выходим из sftp-секции,
            # чтобы не перехватить "пользователь/пароль" от MySQL/CMS
            if sftp_fields_found >= 3:
                in_sftp = False
                # не continue — строка может быть частью комментария
                if INCLUDE_COMMENTS:
                    site["comments"].append(s)
                continue

        # Всё остальное — в комментарии (если включено)
        if INCLUDE_COMMENTS:
            site["comments"].append(s)

    # Валидация: нужны имя, хост, пользователь
    if not (site["name"] and site["host"] and site["user"]):
        return None
    if site["pass"] is None:
        site["pass"] = ""
    return site


def build_xml(sites):
    root = ET.Element("FileZilla3")
    servers = ET.SubElement(root, "Servers")

    for s in sites:
        srv = ET.SubElement(servers, "Server")
        ET.SubElement(srv, "Host").text = s["host"]
        ET.SubElement(srv, "Port").text = str(s["port"])
        ET.SubElement(srv, "Protocol").text = "1"          # SFTP
        ET.SubElement(srv, "Type").text = "0"              # Normal
        ET.SubElement(srv, "User").text = s["user"]
        ET.SubElement(srv, "Pass").text = s["pass"]
        ET.SubElement(srv, "Logontype").text = "1"         # Normal (user/pass)
        ET.SubElement(srv, "TimezoneOffset").text = "0"
        ET.SubElement(srv, "PasvMode").text = "MODE_DEFAULT"
        ET.SubElement(srv, "MaximumMultipleConnections").text = "0"
        ET.SubElement(srv, "EncodingType").text = "Auto"
        ET.SubElement(srv, "BypassProxy").text = "0"
        ET.SubElement(srv, "Name").text = s["name"]
        comments = "\n".join(s["comments"]) if s["comments"] else f"SFTP {s['name']}"
        ET.SubElement(srv, "Comments").text = comments
        ET.SubElement(srv, "Colour").text = "0"
        ET.SubElement(srv, "LocalDir")
        ET.SubElement(srv, "RemoteDir")
        ET.SubElement(srv, "SyncBrowsing").text = "0"
        ET.SubElement(srv, "DirectoryComparison").text = "0"

    # Pretty-print с отступами
    rough = ET.tostring(root, encoding="utf-8")
    pretty = minidom.parseString(rough).toprettyxml(indent="    ", encoding="utf-8")
    # minidom добавляет пустую строку в начале и <?xml ...?> — оставляем как есть
    return pretty.decode("utf-8")


def main():
    if len(sys.argv) != 3:
        print("Использование: python build_filezilla_xml.py input.txt filezilla.xml",
              file=sys.stderr)
        sys.exit(2)

    in_path, out_path = sys.argv[1], sys.argv[2]

    with open(in_path, "r", encoding="utf-8") as f:
        text = f.read()

    sites = parse_blocks(text)
    if not sites:
        print("Не найдено ни одного сайта в шаблоне.", file=sys.stderr)
        sys.exit(1)

    xml_str = build_xml(sites)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(xml_str)

    print(f"Готово: {len(sites)} сайт(ов) записано в {out_path}")
    for s in sites:
        print(f"  - {s['name']}: {s['user']}@{s['host']}:{s['port']}")


if __name__ == "__main__":
    main()
