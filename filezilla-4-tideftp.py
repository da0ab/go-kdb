import base64
import re
import xml.etree.ElementTree as ET

# Сопоставление кодов протоколов FileZilla с TideFTP
PROTOCOLS = {
    "0": "ftp",
    "1": "sftp",
    "3": "ftps-implicit",
    "4": "ftps",
    "6": "ftp",
}

def slugify(text):
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text) or "server"

def parse_filezilla_xml(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    profiles = []

    for server in root.findall(".//Server"):
        name = server.findtext("Name") or "unnamed"
        host = server.findtext("Host") or ""
        port = server.findtext("Port") or ""
        proto_id = server.findtext("Protocol") or "0"
        user = server.findtext("User") or ""
        remote_dir = server.findtext("RemoteDir") or ""
        local_dir = server.findtext("LocalDir") or ""

        protocol = PROTOCOLS.get(proto_id, "sftp")
        profile_id = slugify(name)

        lines = [f"[[profiles]]"]
        lines.append(f'name = "{name}"')
        lines.append(f'protocol = "{protocol}"')
        lines.append(f'host = "{host}"')
        lines.append(f"port = 0")
        if user:
            lines.append(f'user = "{user}"')
        if remote_dir and not remote_dir.startswith("1 0"):
            lines.append(f'path = "{remote_dir}"')
        if local_dir:
            lines.append(f'local_path = "{local_dir}"')
        lines.append(f'start_path = ""')
        profiles.append("\n".join(lines))

    return "\n\n".join(profiles)

if __name__ == "__main__":
    toml_output = parse_filezilla_xml("sites.xml")
    with open("profiles.toml", "w", encoding="utf-8") as f:
        f.write(toml_output)
    print("Готово! Результат сохранен в profiles.toml")
