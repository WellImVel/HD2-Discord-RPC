"""Пишет version_info.txt для PyInstaller (--version-file): в свойствах exe появятся название, версия и автор.
Exe без таких сведений антивирусы подозревают заметно чаще."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def app_version() -> str:
    with open(os.path.join(HERE, "hd2rpc", "config.py"), encoding="utf-8") as f:
        return re.search(r'APP_VERSION = "([^"]+)"', f.read()).group(1)


def build_text(version: str) -> str:
    nums = (re.findall(r"\d+", version) + ["0", "0", "0", "0"])[:4]
    tup = ", ".join(nums)
    dotted = ".".join(nums)
    return """VSVersionInfo(
  ffi=FixedFileInfo(filevers=(%(tup)s), prodvers=(%(tup)s), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'WellImVel'),
      StringStruct('FileDescription', 'Discord Rich Presence for games'),
      StringStruct('FileVersion', '%(dotted)s'),
      StringStruct('InternalName', 'hd2_rpc'),
      StringStruct('OriginalFilename', 'hd2_rpc.exe'),
      StringStruct('ProductName', 'HD2 Rich Presence'),
      StringStruct('ProductVersion', '%(dotted)s')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""" % {"tup": tup, "dotted": dotted}


def main(out: str = "version_info.txt") -> None:
    with open(out, "w", encoding="utf-8") as f:
        f.write(build_text(app_version()))
    print("version file:", out, app_version())


if __name__ == "__main__":
    main(*sys.argv[1:2])
