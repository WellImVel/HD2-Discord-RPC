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


class UnityAndProcessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_unity_build_name_from_app_info(self):
        exe = os.path.join(self.tmp, "Cool Game", "CoolGame.exe")
        write(exe, size=100)
        write(os.path.join(self.tmp, "Cool Game", "CoolGame_Data", "app.info"), "Some Studio\nCool Game: Reborn\n")
        self.assertEqual(library.unity_product_name(exe), "Cool Game: Reborn")
        it = library.item_from_exe(exe)
        self.assertEqual((it["name"], it["source"], it["exe"]), ("Cool Game: Reborn", "Unity", "coolgame.exe"))

    def test_plain_exe_gets_pretty_name(self):
        exe = os.path.join(self.tmp, "x", "my_tool-64.exe")
        write(exe, size=10)
        it = library.item_from_exe(exe)
        self.assertEqual((it["name"], it["source"]), ("My Tool 64", "file"))
        self.assertEqual(library.pretty_name("Blender.exe"), "Blender")

    def test_unity_project_folder(self):
        proj = os.path.join(self.tmp, "MyProj")
        write(os.path.join(proj, "ProjectSettings", "ProjectSettings.asset"),
              "PlayerSettings:\n  companyName: DefaultCompany\n  productName: Space Mining 3000\n  bar: 1\n")
        items = library.items_from_folder(proj)
        self.assertEqual([(i["name"], i["source"], i["exe"]) for i in items],
                         [("Space Mining 3000", "Unity", "unity.exe")])

    def test_game_folder_gives_largest_exes(self):
        write(os.path.join(self.tmp, "g", "game.exe"), size=900)
        write(os.path.join(self.tmp, "g", "UnityCrashHandler64.exe"), size=9000)
        items = library.items_from_folder(os.path.join(self.tmp, "g"))
        self.assertEqual([i["exe"] for i in items], ["game.exe"])

    def test_unity_editor_title(self):
        self.assertEqual(library.unity_title_project(
            "My Project - SampleScene - Windows, Mac, Linux - Unity 2022.3.10f1 <DX11>"), "My Project")
        self.assertEqual(library.unity_title_project("Untitled - Notepad"), "")

    def test_hub_projects_tolerant(self):
        proj = os.path.join(self.tmp, "P1")
        write(os.path.join(proj, "ProjectSettings", "ProjectSettings.asset"), "  productName: From Asset\n")
        hub = os.path.join(self.tmp, "projects-v1.json")
        write(hub, json.dumps({"schema_version": "v1", "data": {
            proj: {"title": "Hub Title", "path": proj},
            "x": {"path": os.path.join(self.tmp, "P2")}, "bad": {"title": "no path"}}}))
        names = [p["name"] for p in library.unity_hub_projects(hub)]
        self.assertEqual(names, ["Hub Title", "P2"])
        write(os.path.join(self.tmp, "broken.json"), "{oops")
        self.assertEqual(library.unity_hub_projects(os.path.join(self.tmp, "broken.json")), [])
        self.assertEqual(library.unity_hub_projects(os.path.join(self.tmp, "none.json")), [])

    def test_known_short_names(self):
        for exe, name in (("mspaint.exe", "Paint"), ("Blender.exe", "Blender"), ("paintdotnet.exe", "Paint.NET"),
                          ("gimp-2.10.exe", "GIMP"), ("krita.exe", "Krita"), ("unity.exe", "Unity")):
            self.assertEqual(library.pretty_name(exe), name)
        self.assertEqual(library.short_name("random.exe"), "")

    def test_unity_title_edge_cases(self):
        t = "FemBeast - FEMBEAST - Windows, Mac, Linux - Unity 2022.3.22f1* <DX11>"
        self.assertEqual(library.unity_title_project(t), "FemBeast")
        self.assertEqual(library.unity_title_project(
            "Dash - Board - Level 1 - Windows, Mac, Linux - Unity 6 (6000.0.23f1) <DX11>"), "Dash - Board")
        self.assertEqual(library.unity_title_project("Proj - Windows, Mac, Linux - Unity 2021.3.1f1"), "Proj")

    def test_refine_name_follows_window_title(self):
        t1 = "FemBeast - Main - Windows, Mac, Linux - Unity 2022.3.22f1* <DX11>"
        t2 = "Other - Main - Windows, Mac, Linux - Unity 2022.3.22f1 <DX11>"
        self.assertEqual(library.refine_name("Unity.exe", "Старое", 7, {7: t1}), "FemBeast")
        self.assertEqual(library.refine_name("Unity.exe", "Старое", 7, {7: t2}), "Other")
        self.assertEqual(library.refine_name("Unity.exe", "Старое", 7, {}), "Старое")       # нет окна: прежнее
        self.assertEqual(library.refine_name("blender.exe", "Blender", 7, {7: t1}), "Blender")

    def test_auto_name(self):
        t = {5: "FemBeast - Main - Windows, Mac, Linux - Unity 2022.3.22f1* <DX11>"}
        self.assertEqual(library.auto_name("Unity.exe", "", 5, t), "FemBeast")
        self.assertEqual(library.auto_name("unity.exe", "", 5, {}), "Unity")
        self.assertEqual(library.auto_name("mspaint.exe"), "Paint")
        self.assertEqual(library.auto_name("my_tool.exe", "/нет/такого"), "My Tool")
        self.assertEqual(library.file_description("/нет/такого"), "")

    def test_find_unity_projects_and_parent_folder(self):
        for name in ("A", "B"):
            write(os.path.join(self.tmp, "Projects", name, "ProjectSettings", "ProjectSettings.asset"),
                  "  productName: Proj %s\n" % name)
            os.makedirs(os.path.join(self.tmp, "Projects", name, "Assets"), exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "Projects", "NotUnity"))
        found = library.find_unity_projects([os.path.join(self.tmp, "Projects")])
        self.assertEqual([os.path.basename(p) for p in found], ["A", "B"])
        items = library.items_from_folder(os.path.join(self.tmp, "Projects"))        # папка с проектами
        self.assertEqual(sorted(i["name"] for i in items), ["Proj A", "Proj B"])
        self.assertTrue(all(i["exe"] == "unity.exe" for i in items))
        # проект без ProjectSettings.asset, но с Assets и ProjectSettings
        bare = os.path.join(self.tmp, "Bare")
        os.makedirs(os.path.join(bare, "Assets")); os.makedirs(os.path.join(bare, "ProjectSettings"))
        self.assertEqual(library.items_from_folder(bare)[0]["name"], "Bare")

    def test_unity_projects_merge_sources(self):
        proj = os.path.join(self.tmp, "Docs", "Same")
        write(os.path.join(proj, "ProjectSettings", "ProjectSettings.asset"), "  productName: Same Name\n")
        hub = os.path.join(self.tmp, "hub.json")
        write(hub, json.dumps([{"title": "Same Name", "path": proj}]))
        items = library.unity_projects(hub, roots=[os.path.join(self.tmp, "Docs")])
        self.assertEqual(len(items), 1)                         # один проект из двух источников

    def test_registry_reader_is_safe_off_windows(self):
        self.assertIsInstance(library.unity_recent_projects(), list)

    def test_running_apps_only_windowed_by_default(self):
        import psutil
        me = psutil.Process()
        titles = {me.pid: "x"}
        apps = library.running_apps(titles={os.getpid() + 999999: "nope"})
        self.assertEqual(apps, [])                               # нет окон -> пусто
        everything = library.running_apps(all_procs=True, titles={})
        self.assertTrue(everything)                              # все процессы вне папки Windows
        self.assertTrue(all(a["running"] and a["exe"] for a in everything))
        self.assertNotIn(me.name().lower(), {a["exe"] for a in library.running_apps(titles=titles)})  # саму себя не показываем

    def test_list_programs_includes_hub_and_dedupes(self):
        hub = os.path.join(self.tmp, "p.json")
        write(hub, json.dumps([{"title": "Space Mining 3000", "path": os.path.join(self.tmp, "SM")}]))
        items = library.list_programs(steam_root="", epic_dir=self.tmp, titles={}, hub_path=hub, unity_roots=[])
        hit = [i for i in items if i["name"] == "Space Mining 3000"]
        self.assertEqual(len(hit), 1)
        self.assertEqual((hit[0]["source"], library.exe_for(hit[0])), ("Unity", "unity.exe"))


if __name__ == "__main__":
    unittest.main()
