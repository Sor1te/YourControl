import ctypes
import os
import shutil
import string
import subprocess
import sys
import winreg
from pathlib import Path
from re import fullmatch
import logging


log_file = Path(__file__).parent / "app.log"
logging.basicConfig(
    level=logging.INFO,  # Пишем события уровня INFO и выше (WARNING, ERROR)
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),  # Запись в файл
        logging.StreamHandler(),  # Дублирование в консоль при разработке
    ],
)
logger = logging.getLogger("ControlApp")


DEFAULT_HOSTS_CONTENT = """# Copyright (c) 1993-2009 Microsoft Corp.
#
# This is a sample HOSTS file used by Microsoft TCP/IP for Windows.
#
127.0.0.1       localhost
::1             localhost
"""

def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def run_as_admin():
    """Перезапускает текущий скрипт с правами администратора."""
    params = " ".join(f'"{arg}"' for arg in sys.argv)
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    sys.exit(0)

def get_system_hosts_path() -> str:
    reg_path = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters"
    default_base = r"%SystemRoot%\System32\drivers\etc"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as key:
            base_path, _ = winreg.QueryValueEx(key, "DataBasePath")
    except FileNotFoundError:
        base_path = default_base
    return os.path.join(os.path.expandvars(base_path), "hosts")

def search_hosts(roots: list[str], target_path: str) -> list[str]:
    found = []
    target_norm = os.path.normcase(os.path.abspath(target_path))
    skip_dirs = {
        "$recycle.bin", "system volume information", "windows",
        "program files", "program files (x86)", "programdata",
        "appdata", ".git", "node_modules", "__pycache__"
    }

    for root_dir in roots:
        if not os.path.exists(root_dir):
            continue
        for current_root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d.lower() not in skip_dirs]
            for filename in files:
                if filename.lower() in ("hosts", "hosts.txt"):
                    full_path = os.path.abspath(os.path.join(current_root, filename))
                    if os.path.normcase(full_path) != target_norm and full_path not in found:
                        found.append(full_path)
    return found

def flush_dns():
    subprocess.run(["ipconfig", "/flushdns"], check=True, stdout=subprocess.DEVNULL)
    logger.info("Кэш DNS успешно обновлён.")

def create_default_hosts(target_path: str):
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    with open(target_path, "w", encoding="ascii", newline="\r\n") as f:
        f.write(DEFAULT_HOSTS_CONTENT)
    logger.info(f"Создан новый стандартный файл hosts:\n  {target_path}")
    flush_dns()

def find_or_create_hosts():
    target_path = get_system_hosts_path()

    if os.path.isfile(target_path):
        logger.info(f"Файл hosts уже находится на своём месте:\n  {target_path}")
        return

    user_profile = os.path.expanduser("~")
    logger.info("Быстрый поиск в папке пользователя (Загрузки, Рабочий стол, Документы)...")
    candidates = search_hosts([user_profile], target_path)

    if not candidates:
        logger.info("В папке пользователя не найдено. Сканирую локальные диски...")
        drives = [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.exists(f"{letter}:\\")]
        candidates = search_hosts(drives, target_path)

    if not candidates:
        logger.info("Перемещённый файл нигде не найден.")
        create_default_hosts(target_path)
        return

    chosen_file = candidates[0]
    if len(candidates) > 1:
        logger.info("\nНайдено несколько файлов:")
        for idx, path in enumerate(candidates, 1):
            logger.info(f"{idx}. {path}")
        choice = input("\nВведите номер нужного файла (по умолчанию 1): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(candidates):
            chosen_file = candidates[int(choice) - 1]

    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        shutil.move(chosen_file, target_path)
        logger.info(f"\nГотово! Файл из:\n  {chosen_file}\nперемещён в:\n  {target_path}")
        flush_dns()
    except Exception as e:
        logger.warning(f"Не удалось переместить файл: {e}")

def add_host(url: str, is_admin: bool):
    if is_admin:
        target = Path(get_system_hosts_path())
        if target.exists():
            shutil.copy2(target, target.with_suffix(".bak"))
        data = target.read_text(encoding="ascii")
        target.write_text(f"{data}\n127.0.0.1\t{url}", encoding="ascii")

    else:
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)


def delete_host(url: str, is_admin: bool):
    if is_admin:
        target = Path(get_system_hosts_path())
        if target.exists():
            shutil.copy2(target, target.with_suffix(".bak"))
        reg_ip = r"^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$"
        reg_url = r'(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}'
        row = ''
        temp = ''
        t = 0
        for i in target.read_text().split():
            is_ip = fullmatch(reg_ip, i)
            if is_ip:
                if t % 2 == 0:
                    temp += i + '\t'
                    t += 1
                else:
                    t += 2
                continue
            is_url = fullmatch(reg_url, i)
            if url == i:
                temp = ''
                t += 1
            elif is_url:
                if t % 2 != 0:
                    row += temp + i + '\n'
                else:
                    t += 1
                    row += f'127.0.0.{t}' + '\t' + i + '\n'
                temp = ''
                t += 1
        target.write_text(row)
    else:
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)

def get_hosts() -> list:
    target = Path(get_system_hosts_path())
    if target.exists():
        shutil.copy2(target, target.with_suffix(".bak"))
    data = target.read_text(encoding="ascii")
    res = []
    reg_url = r'(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}'
    for i in data.split():
        if fullmatch(reg_url, i):
            res.append(i)
    return res

def is_unique(url: str):
    if is_admin():
        target = Path(get_system_hosts_path())
        if target.exists():
            shutil.copy2(target, target.with_suffix(".bak"))
        for i in target.read_text(encoding="ascii").split():
            if i == url:
                return False
        return True
    else:
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)

