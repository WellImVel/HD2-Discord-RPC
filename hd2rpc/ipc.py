"""Подключение к Discord по именованному каналу (Windows).

Новые клиенты Discord (например, Discord Phoenix) создают канал discord-ipc-N, но pypresence его не
видит: её проверка os.path.exists() для такого канала возвращает False и выходит DiscordNotFound.
Здесь свой поиск каналов и запасной путь подключения напрямую."""
import os
import re
import sys

PIPE_DIR = "\\\\.\\pipe"
_NAME = re.compile(r"^discord-ipc-(\d+)$")


def pipe_numbers(names=None) -> list:
    """Номера найденных каналов discord-ipc-N по возрастанию."""
    if names is None:
        if sys.platform != "win32":
            return []
        try:
            names = os.listdir(PIPE_DIR)
        except OSError:
            return []
    return sorted(int(m.group(1)) for m in (_NAME.match(n) for n in names) if m)


def fallback_path(pipe=None, names=None):
    nums = pipe_numbers(names)
    if pipe is not None:
        nums = [n for n in nums if n == int(pipe)]
    return "%s\\discord-ipc-%d" % (PIPE_DIR, nums[0]) if nums else None


_installed = False


def install_pipe_fallback() -> None:
    """Если pypresence не нашла канал, подсовываем найденный нами (один раз, только Windows)."""
    global _installed
    if _installed or sys.platform != "win32":
        return
    from pypresence import baseclient
    original = baseclient.get_ipc_path

    def patched(pipe=None):
        return original(pipe) or fallback_path(pipe)

    baseclient.get_ipc_path = patched
    _installed = True
