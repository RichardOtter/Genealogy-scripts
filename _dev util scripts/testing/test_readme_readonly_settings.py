import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "Build doc" / "Build-ReadMe-files.py"
spec = importlib.util.spec_from_file_location("readme_build", SCRIPT)
readme_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readme_build)


class ReadonlySettingsTests(unittest.TestCase):
    def test_uses_generated_folder_and_preserves_existing_settings(self):
        for folder in ("_doc", "another folder"):
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                settings_file = root / ".vscode" / "settings.json"
                settings_file.parent.mkdir()
                settings_file.write_text(json.dumps({
                    "editor.tabSize": 4,
                    "files.readonlyInclude": {"existing.txt": True},
                }), encoding="utf-8")

                readme_build.create_vscode_readonly_settings(
                    root, root / folder / "docs-generated")

                settings = json.loads(settings_file.read_text(encoding="utf-8"))
                self.assertEqual(settings["editor.tabSize"], 4)
                self.assertEqual(settings["files.readonlyInclude"], {
                    "existing.txt": True,
                    f"{folder}/docs-generated/**": True,
                })


if __name__ == "__main__":
    unittest.main()
