import json
import os
import tempfile
import unittest

import _path  # noqa: F401
from hd2rpc import library


def write(path, text="", size=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode("utf-8") + b"\0" * size)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.steam = os.path.join(self.tmp, "Steam")
        self.lib2 = os.path.join(self.tmp, "SteamLibrary")
        write(os.path.join(self.steam, "steamapps", "libraryfolders.vdf"),
              '"libraryfolders" { "0" { "path" "%s" } "1" { "path" "%s" } }' % (
                  self.steam.replace("\\", "\\\\"), self.lib2.replace("\\", "\\\\")))
        write(os.path.join(self.steam, "steamapps", "appmanifest_1.acf"),
              '"AppState" { "appid" "1" "name" "Valheim" "installdir" "Valheim" }')
        write(os.path.join(self.lib2, "steamapps", "appmanifest_2.acf"),
              '"AppState" { "name" "Wallpaper Engine" "installdir" "wallpaper_engine" }')
        write(os.path.join(self.lib2, "steamapps", "common", "wallpaper_engine", "wallpaper64.exe"), size=500)
        write(os.path.join(self.steam, "steamapps", "common", "Valheim", "valheim.exe"), size=900)
        write(os.path.join(self.steam, "steamapps", "common", "Valheim", "UnityCrashHandler64.exe"), size=9000)
        self.epic = os.path.join(self.tmp, "Manifests")
        write(os.path.join(self.epic, "a.item"), json.dumps(
            {"DisplayName": "Fortnite", "InstallLocation": os.path.join(self.tmp, "Fortnite"),
             "LaunchExecutable": "FortniteGame/Binaries/Win64/FortniteClient-Win64-Shipping.exe"}))
        write(os.path.join(self.epic, "broken.item"), "{not json")

    def test_steam_two_libraries(self):
        names = {g["name"] for g in library.steam_games(self.steam)}
        self.assertEqual(names, {"Valheim", "Wallpaper Engine"})

    def test_epic(self):
        g = library.epic_games(self.epic)
        self.assertEqual([x["name"] for x in g], ["Fortnite"])
        self.assertEqual(g[0]["exe"], "fortniteclient-win64-shipping.exe")

    def test_find_exes_skips_helpers_and_sorts(self):
        d = os.path.join(self.steam, "steamapps", "common", "Valheim")
        self.assertEqual(library.find_exes(d), ["valheim.exe"])

    def test_list_and_exe_for(self):
        items = library.list_programs(steam_root=self.steam, epic_dir=self.epic)
        by = {i["name"]: i for i in items}
        for n in ("Valheim", "Wallpaper Engine", "Fortnite"):
            self.assertIn(n, by)
        self.assertEqual(library.exe_for(by["Valheim"]), "valheim.exe")
        self.assertEqual(library.exe_for(by["Fortnite"]), "fortniteclient-win64-shipping.exe")
        self.assertEqual(library.exe_for({"name": "x", "dir": os.path.join(self.tmp, "nope")}), "")


if __name__ == "__main__":
    unittest.main()
