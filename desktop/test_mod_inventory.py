import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mod_inventory import (
    MOD_GUIDE,
    build_inventory,
    group_catalog,
    inventory,
    load_catalog,
    render_detail,
    vendor_file,
)


REPO_ROOT = Path(__file__).resolve().parents[2] / "mods" / "mods"


def write_manifest(root, mid, **fields):
    folder = root / mid
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "schema": 1,
        "id": mid,
        "name": mid,
        "summary": mid + " summary",
        "type": "snippets",
        "env": None,
        "purpose": "plot",
        "source": {"kind": "local", "url": "local://" + mid, "ref": None, "sha": None},
        "install": {},
        "routes": [],
        "templates": [],
    }
    data.update(fields)
    (folder / "mod.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    return folder


def write_state(path, mods):
    path.write_text(json.dumps({"schema": 1, "mods": mods}, ensure_ascii=False), encoding="utf8")
    return path


class ActualInventoryTests(unittest.TestCase):
    def test_actual_catalog_has_23_mods_and_complete_guides(self):
        catalog = load_catalog(REPO_ROOT)
        records = build_inventory(REPO_ROOT, REPO_ROOT / "missing-state.json")
        ids = {record["id"] for record in records}
        task_ids = {
            mid
            for group in catalog["tasks"]
            for mid in group["tools"]
        }

        self.assertEqual(len(records), 23)
        self.assertEqual(ids, task_ids)
        self.assertEqual(set(MOD_GUIDE), ids)
        self.assertNotIn("sci-box", ids)
        self.assertNotIn("make-my-figure", ids)
        self.assertTrue(all(record["status"] == "状态未知" for record in records))

        groups, hints, projects = group_catalog(catalog, ids)
        self.assertEqual(len(groups), 7)
        self.assertEqual(sum(len(items) for items in groups.values()), 23)
        self.assertEqual(len(hints), 23)
        self.assertEqual(len(projects), 5)

    def test_actual_local_templates_are_compared_with_manifest(self):
        records = {
            record["id"]: record
            for record in build_inventory(REPO_ROOT, REPO_ROOT / "missing-state.json")
        }
        figure = records["sci-figure"]

        self.assertIn("templates/design_stats.py", figure["templates"])
        self.assertTrue(figure["source_exists"])
        self.assertTrue(figure["latest_change"])
        self.assertEqual(
            set(figure["templates"]),
            (set(figure["declared_templates"]) - set(figure["missing_templates"]))
            | set(figure["extra_templates"]),
        )

    def test_capabilities_and_alternatives_follow_actual_integration(self):
        records = {
            record["id"]: record
            for record in build_inventory(REPO_ROOT, REPO_ROOT / "missing-state.json")
        }
        self.assertIn("journal_profiles", " ".join(records["sci-figure"]["workbench"]))
        self.assertIn("paired-effect.R", " ".join(records["ggpubfigs"]["workbench"]))
        self.assertIn("colorcet/fire", " ".join(records["colorcet"]["workbench"]))
        self.assertIn("Dose-response · LL.4", " ".join(records["drc"]["workbench"]))
        self.assertIn("pathway_stats.py", " ".join(records["enrichment-gseapy"]["workbench"]))
        self.assertIn("expression.R", " ".join(records["limma"]["workbench"]))
        self.assertIn("Interval plot", " ".join(records["prism"]["workbench"]))
        self.assertIn("未直接接入", " ".join(records["icarus-figures"]["workbench"]))
        self.assertEqual(records["grobid-bridge"]["alternatives"], [])

        palette_targets = {
            item["kind"] for item in records["khroma"]["alternatives"]
        }
        self.assertIn("palette", palette_targets)
        self.assertIn(
            "ggpubfigs",
            {item["target"] for item in records["sci-figure"]["alternatives"]},
        )
        self.assertIn(
            "intervals",
            {item["target"] for item in records["spss"]["alternatives"]},
        )

    def test_detail_has_version_path_capability_and_overlap_sections(self):
        records = {
            record["id"]: record
            for record in build_inventory(REPO_ROOT, REPO_ROOT / "missing-state.json")
        }
        detail = render_detail(records["colorcet"])
        for heading in ("版本与源码", "工作台接入", "重叠与替代", "版本对照", "路径对照"):
            self.assertIn(heading, detail)
        self.assertIn("配色对照", detail)
        self.assertIn("palettable", detail)


class SyntheticInventoryTests(unittest.TestCase):
    def test_python_version_and_path_from_install_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root = temp / "mods"
            folder = write_manifest(
                root,
                "demo-py",
                type="pypkg",
                env="figkit",
                summary="Python demo",
                source={"kind": "github", "url": "https://example.invalid/demo-py",
                        "ref": "1.2.3", "sha": None},
                install={"spec": "demo-py", "dist": "demo-py", "import_name": "demo"},
                templates=["templates/demo.py"],
            )
            (folder / "templates").mkdir()
            (folder / "templates/demo.py").write_text("print('demo')\n", encoding="utf8")
            (folder / "templates/extra.py").write_text("print('extra')\n", encoding="utf8")

            venv = temp / "venv"
            scripts = venv / "Scripts"
            site = venv / "Lib/site-packages"
            scripts.mkdir(parents=True)
            package = site / "demo"
            package.mkdir(parents=True)
            (package / "__init__.py").write_text("__version__ = '1.2.3'\n", encoding="utf8")
            metadata = site / "demo_py-1.2.3.dist-info"
            metadata.mkdir()
            (metadata / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.2.3\n", encoding="utf8")
            python = scripts / "python.exe"
            python.write_bytes(b"")
            recorded = temp / "vendor/demo-py/src"
            recorded.mkdir(parents=True)
            state = write_state(temp / "_state.json", {
                "demo-py": {
                    "phase": {"fetched": True, "activated": True},
                    "resolved": {"ref_requested": "1.2.3"},
                    "installed": {"target": str(python), "pkg_root": str(recorded),
                                  "at": "2026-12-28 10:00", "method": ["-m", "pip", "install"]},
                    "verify": {"ok": True, "detail": f"demo @ {package / '__init__.py'}"},
                },
            })

            record = build_inventory(root, state)[0]

            self.assertEqual(record["status"], "已装载")
            self.assertEqual(record["installed_version"], "1.2.3")
            self.assertEqual(Path(record["installed_path"]), package)
            self.assertEqual(Path(record["recorded_path"]), recorded)
            self.assertEqual(record["version_relation"], "一致（1.2.3）")
            self.assertEqual(record["path_relation"], "状态源码缓存与运行包分离")
            self.assertFalse(record["path_match"])
            self.assertEqual(record["extra_templates"], ["templates/extra.py"])
            detail = render_detail(record)
            self.assertIn("1.2.3", detail)
            self.assertIn(str(package), detail)
            self.assertIn("运行包分离", detail)

    def test_r_version_and_library_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root = temp / "mods"
            write_manifest(
                root,
                "demo-r",
                type="rpkg",
                env="r",
                source={"kind": "cran", "url": "https://cran.example/demoR",
                        "ref": "CRAN 当前版本", "sha": None},
                install={"pkg": "demoR", "import_name": "demoR"},
            )
            library = temp / "R/library"
            package = library / "demoR"
            package.mkdir(parents=True)
            (package / "DESCRIPTION").write_text(
                "Package: demoR\nVersion: 2.4-1\n", encoding="utf8"
            )
            state = write_state(temp / "_state.json", {
                "demo-r": {
                    "phase": {"fetched": True, "activated": True},
                    "installed": {"target": str(library), "pkg_root": str(temp / "vendor/demo-r")},
                    "verify": {"ok": True, "detail": f"demoR 2.4-1 @ {package}"},
                },
            })

            record = build_inventory(root, state)[0]

            self.assertEqual(record["installed_version"], "2.4-1")
            self.assertEqual(Path(record["installed_path"]), package)
            self.assertEqual(record["version_relation"], "上游为动态/系列声明；实际 2.4-1")
            self.assertEqual(record["path_relation"], "运行包在位；状态源码缓存不存在")

    def test_local_source_path_is_compared_without_modifying_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root = temp / "mods"
            local = write_manifest(root, "local-snip")
            (local / "templates").mkdir()
            (local / "templates/example.py").write_text("print('ok')\n", encoding="utf8")
            write_manifest(root, "disabled-mod")
            old = temp / "old/local-snip"
            old.mkdir(parents=True)
            state = write_state(temp / "_state.json", {
                "local-snip": {
                    "phase": {"activated": True},
                    "installed": {"pkg_root": str(old)},
                },
                "disabled-mod": {
                    "phase": {"activated": True},
                    "enabled": False,
                },
            })
            before = state.read_bytes()

            records = {record["id"]: record for record in build_inventory(root, state)}

            self.assertEqual(records["local-snip"]["status"], "已装载")
            self.assertIn("不同", records["local-snip"]["path_relation"])
            self.assertFalse(records["local-snip"]["path_match"])
            self.assertEqual(records["disabled-mod"]["status"], "后端禁用")
            self.assertEqual(state.read_bytes(), before)
            self.assertEqual(inventory(root, state)[0][0], "disabled-mod")

    def test_missing_state_is_unknown_and_invalid_records_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root = temp / "mods"
            write_manifest(root, "simple")
            record = build_inventory(root, temp / "missing.json")[0]
            self.assertEqual(record["status"], "状态未知")
            self.assertIsNone(record["path_match"])

            bad_state = temp / "bad.json"
            bad_state.write_text('{"mods": []}', encoding="utf8")
            with self.assertRaises(ValueError):
                build_inventory(root, bad_state)

            wrong = root / "wrong"
            wrong.mkdir()
            (wrong / "mod.json").write_text('{"id":"other"}', encoding="utf8")
            with self.assertRaises(ValueError):
                build_inventory(root, temp / "missing.json")

    def test_vendor_file_honours_environment_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            vendor = temp / "vendor"
            config = temp / "envs.json"
            config.write_text(
                json.dumps({"mods_vendor": "{root}/vendor"}),
                encoding="utf8",
            )
            env = {"SCI_FIG_ROOT": str(temp), "SCI_FIG_ENVS": str(config)}
            with patch.dict(os.environ, env, clear=False):
                self.assertEqual(vendor_file(), vendor / "_state.json")

            config.write_text("{broken", encoding="utf8")
            with patch.dict(os.environ, env, clear=False):
                with self.assertRaises(ValueError):
                    vendor_file()


if __name__ == "__main__":
    unittest.main()
