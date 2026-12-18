"""Настоящие картинки вашего приложения Discord для предпросмотра.

Ключи картинок (Art Assets) публично видны по Application ID: список лежит на discord.com, сами
файлы на cdn.discordapp.com. Программа берёт их только чтобы нарисовать предпросмотр в окне."""
import re

from . import covers

LIST_URL = "https://discord.com/api/v10/oauth2/applications/%s/assets"
CDN_URL = "https://cdn.discordapp.com/app-assets/%s/%s.png"


def asset_ids(client_id: str) -> dict:
    """{ключ: id файла} для приложения."""
    if not re.fullmatch(r"\d{5,25}", str(client_id)):
        raise ValueError("bad application id")
    data = covers.http_json(LIST_URL % client_id)
    return {str(a["name"]): str(a["id"]) for a in data if isinstance(a, dict) and "name" in a and "id" in a} \
        if isinstance(data, list) else {}


def fetch_asset(client_id: str, key: str, ids: dict = None) -> bytes:
    """Картинка по ключу (PNG-байты) или ValueError, если такого ключа у приложения нет."""
    ids = ids if ids is not None else asset_ids(client_id)
    if key not in ids:
        raise ValueError("no such asset")
    return covers.download_image(CDN_URL % (client_id, ids[key]))
