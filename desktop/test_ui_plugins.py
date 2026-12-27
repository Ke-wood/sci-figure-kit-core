import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ui_plugins import Preferences, discover


API_VERSION = "figure-studio.ui/1"


def make_manifest(plugin_id, *, title="示例插件", command="查看摘要", fields=("project", "rows")):
    return {
        "api": API_VERSION,
        "id": plugin_id,
        "title": title,
        "command": command,
        "fields": list(fields),
    }


class UiPluginsTestCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write_manifest(self, plugins_root, plugin_id, payload):
        folder = plugins_root / plugin_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "plugin.json"
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path


class DiscoverTests(UiPluginsTestCase):
    def test_discover_keeps_valid_plugins_and_isolates_bad_manifests(self):
        plugins_root = self.root / "plugins"
        alpha = make_manifest("alpha", title="同名展示")
        beta = make_manifest("beta", title="同名展示", fields=("columns",))
        self.write_manifest(plugins_root, "alpha", alpha)
        self.write_manifest(plugins_root, "beta", beta)
        (plugins_root / "no-manifest").mkdir()
        self.write_manifest(plugins_root, "broken-json", "{not-json")
        self.write_manifest(
            plugins_root,
            "wrong-id",
            make_manifest("another-id"),
        )

        found, issues = discover(plugins_root)

        self.assertEqual(set(found), {"alpha", "beta"})
        self.assertEqual(found["alpha"], alpha)
        self.assertEqual(found["beta"], beta)
        self.assertEqual(len(issues), 2)
        self.assertTrue(any(issue.startswith("broken-json · ") for issue in issues))
        self.assertTrue(any(issue.startswith("wrong-id · ") for issue in issues))

    def test_discover_rejects_executable_fields(self):
        plugins_root = self.root / "plugins"
        extra_exec = make_manifest("extra-exec")
        extra_exec["exec"] = "python evil.py"
        self.write_manifest(plugins_root, "extra-exec", extra_exec)

        list_command = make_manifest("list-command")
        list_command["command"] = ["python", "evil.py"]
        self.write_manifest(plugins_root, "list-command", list_command)

        self.write_manifest(
            plugins_root,
            "script-field",
            make_manifest("script-field", fields=("project", "script")),
        )

        found, issues = discover(plugins_root)

        self.assertEqual(found, {})
        reported = {issue.split(" · ", 1)[0] for issue in issues}
        self.assertEqual(reported, {"extra-exec", "list-command", "script-field"})


class PreferencesTests(UiPluginsTestCase):
    def test_toggle_is_independent_and_persisted(self):
        preferences_root = self.root / "config" / "nested"
        preferences = Preferences(preferences_root)

        self.assertEqual(preferences.error, "")
        self.assertEqual(preferences.enabled, set())

        preferences.toggle("alpha", True)
        self.assertEqual(preferences.enabled, {"alpha"})

        preferences.toggle("beta", True)
        self.assertEqual(preferences.enabled, {"alpha", "beta"})
        self.assertEqual(
            json.loads(preferences.path.read_text("utf-8")),
            ["alpha", "beta"],
        )

        preferences.toggle("alpha", False)
        self.assertEqual(preferences.enabled, {"beta"})
        self.assertEqual(
            json.loads(preferences.path.read_text("utf-8")),
            ["beta"],
        )

        reloaded = Preferences(preferences_root)
        self.assertEqual(reloaded.error, "")
        self.assertEqual(reloaded.enabled, {"beta"})

    def test_same_named_mod_manifest_and_state_remain_unchanged(self):
        plugin_id = "table-info"
        mods_root = self.root / "mods"
        mod_manifest = mods_root / plugin_id / "mod.json"
        mod_manifest.parent.mkdir(parents=True)
        mod_manifest.write_text(
            json.dumps({"id": plugin_id, "type": "snippets"}),
            encoding="utf-8",
        )
        mod_state = mods_root / "_state.json"
        mod_state.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "mods": {
                        plugin_id: {
                            "installed": True,
                            "enabled": False,
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        manifest_before = mod_manifest.read_bytes()
        state_before = mod_state.read_bytes()

        plugins_root = self.root / "plugins"
        self.write_manifest(plugins_root, plugin_id, make_manifest(plugin_id))
        found, issues = discover(plugins_root)
        self.assertEqual(issues, [])
        self.assertIn(plugin_id, found)

        preferences = Preferences(self.root / "preferences")
        for enabled in (True, False):
            preferences.toggle(plugin_id, enabled)
            self.assertEqual(preferences.enabled, {plugin_id} if enabled else set())
            self.assertEqual(mod_manifest.read_bytes(), manifest_before)
            self.assertEqual(mod_state.read_bytes(), state_before)

    def test_bad_config_blocks_toggle_without_overwriting_file(self):
        cases = {
            "malformed-json": '{"alpha":',
            "wrong-root-type": '{"alpha": true}',
            "non-string-entry": '["alpha", 7]',
        }
        for label, payload in cases.items():
            with self.subTest(label=label), TemporaryDirectory() as temp:
                preferences_root = Path(temp)
                config_path = preferences_root / "ui-plugins-v1.json"
                config_path.write_text(payload, encoding="utf-8")
                original = config_path.read_bytes()

                preferences = Preferences(preferences_root)

                self.assertTrue(preferences.error)
                self.assertEqual(preferences.enabled, set())
                with self.assertRaises(OSError) as raised:
                    preferences.toggle("alpha", True)
                self.assertEqual(str(raised.exception), preferences.error)
                self.assertEqual(preferences.enabled, set())
                self.assertEqual(config_path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
