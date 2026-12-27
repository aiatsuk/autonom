"""The brand: one mark, six palettes, and icons that survive an install.

The mark's path is approved artwork, so its checksum is pinned and every copy
(the SVG files, the Canvas, the reports) is compared with it. The rest covers
what `validate_plugin.py` checks about icons and colors, and that
`install_skills.sh` carries a skill's icon to where an agent reads it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_plugin  # noqa: E402
from autonom_lib import brand  # noqa: E402

PLUGIN = ROOT / "plugins/autonom"
ASSETS = PLUGIN / "assets"
SKILLS = PLUGIN / "skills"
MARK_SHA256 = "1ed5fab167acc98d3ff4122e6f165c4ea4f1c9ece874251dbaf16069cd5a3c8d"

# name -> (background, foreground, brand_color of its skills)
PALETTES = {
    "wine": ("#9E1938", "#FFE5E7", "#9E1938"),
    # The cream background would vanish on a white page, so its skills take the foreground.
    "cream": ("#FFECBA", "#B63319", "#B63319"),
    "lavender": ("#C5BEFF", "#2B1958", "#C5BEFF"),
    "forest": ("#113D39", "#C8FABB", "#113D39"),
    "coral": ("#FF754B", "#39172F", "#FF754B"),
    "cobalt": ("#203ED1", "#FFF3C9", "#203ED1"),
}
CHAPTERS = {
    "wine": ("autonom", "autonom-setup", "project-router", "toolchain-doctor", "mobile-session"),
    "cream": ("mobile-screen", "android-emulator-browser", "android-app-actions",
              "android-debugger-agent", "ios-debugger-agent", "flutter-debugger-agent"),
    "lavender": ("mobile-network", "android-runtime-performance", "android-memory-leaks",
                 "compose-performance-audit", "flutter-performance-audit",
                 "flutter-memory-leaks"),
    "forest": ("mobile-flow", "mobile-memory", "ticket-pretest"),
    "coral": ("flutter-testing", "flutter-release-validation"),
    "cobalt": ("android-project-setup", "ios-project-setup", "flutter-android-platform"),
}


def marks(text: str) -> list[str]:
    """The paths in ``text`` that are the approved mark."""
    return [path for path in re.findall(r'"(M148[^"]+)"', text)
            if hashlib.sha256(path.encode()).hexdigest() == MARK_SHA256]


class ArtworkTests(unittest.TestCase):
    def test_every_copy_of_the_mark_is_the_approved_path(self) -> None:
        canvas = SKILLS / "android-emulator-browser/scripts/canvas-ui.mjs"
        library = ROOT / "scripts/autonom_lib/brand.py"
        with_mark = [ASSETS / f"autonom-{name}.svg" for name in
                     ("mark", "logo", "logo-light", "logo-dark", "logo-vertical", "favicon")]
        with_mark += [ASSETS / f"palettes/{name}.svg" for name in PALETTES]
        for path in [*with_mark, canvas, library]:
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(len(re.findall(r'"M148', text)), 1)
                self.assertEqual(len(marks(text)), 1)
        self.assertEqual(len(marks(brand.MARK_SVG)), 1)
        self.assertEqual(len(marks(unquote(brand.FAVICON))), 1)
        self.assertNotIn("://", brand.FAVICON)

    def test_light_and_dark_logos_are_the_master_in_one_color(self) -> None:
        master = (ASSETS / "autonom-logo.svg").read_text(encoding="utf-8")
        for name, color in (("light", "#9E1938"), ("dark", "#FFE5E7")):
            with self.subTest(logo=name):
                text = (ASSETS / f"autonom-logo-{name}.svg").read_text(encoding="utf-8")
                self.assertEqual(text, master.replace("currentColor", color))

    def test_tiles_use_the_pair_of_their_palette(self) -> None:
        self.assertEqual({path.stem for path in (ASSETS / "palettes").iterdir()}, set(PALETTES))
        for name, (background, foreground, _color) in PALETTES.items():
            with self.subTest(palette=name):
                text = (ASSETS / f"palettes/{name}.svg").read_text(encoding="utf-8")
                self.assertEqual(re.findall(r'fill="(#[^"]+)"', text), [background, foreground])
        small = (ASSETS / "autonom-favicon.svg").read_text(encoding="utf-8")
        for text in (small, unquote(brand.FAVICON)):
            self.assertEqual(re.findall(r'fill="(#[^"]+)"', text), list(PALETTES["wine"][:2]))

    def test_plugin_icon_is_a_square_without_transparency(self) -> None:
        data = (ASSETS / "autonom.png").read_bytes()
        width, height, _depth, color_type = struct.unpack(">IIBB", data[16:26])
        self.assertEqual((width, height), (1024, 1024))
        self.assertIn(color_type, (2, 3), "an alpha channel lets the page show through")
        self.assertNotIn(b"tRNS", data)

    def test_readme_opens_with_the_logo(self) -> None:
        opening = (ROOT / "README.md").read_text(encoding="utf-8")[:700]
        for name in ("dark", "light"):
            path = f"plugins/autonom/assets/autonom-logo-{name}.svg"
            self.assertIn(f'="{path}"', opening)
            self.assertTrue((ROOT / path).is_file())
        self.assertIn('alt="Autonom"', opening)


class ChapterTests(unittest.TestCase):
    def test_every_skill_wears_the_tile_of_its_chapter(self) -> None:
        chapters = {skill: palette for palette, skills in CHAPTERS.items() for skill in skills}
        self.assertEqual(set(chapters), {path.parent.name for path in SKILLS.glob("*/SKILL.md")})
        for skill, palette in sorted(chapters.items()):
            with self.subTest(skill=skill):
                fields = validate_plugin.parse_interface(
                    (SKILLS / skill / "agents/openai.yaml").read_text(encoding="utf-8"))
                self.assertEqual(fields["icon_small"], '"./assets/icon.svg"')
                self.assertEqual(fields["icon_large"], '"./assets/icon.svg"')
                self.assertEqual(fields["brand_color"], f'"{PALETTES[palette][2]}"')
                self.assertEqual((SKILLS / skill / "assets/icon.svg").read_bytes(),
                                 (ASSETS / f"palettes/{palette}.svg").read_bytes())

    def test_the_plugin_itself_is_wine(self) -> None:
        manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["interface"]["brandColor"], "#9E1938")
        fields = validate_plugin.parse_interface(
            (PLUGIN / "agents/openai.yaml").read_text(encoding="utf-8"))
        self.assertEqual(fields["brand_color"], '"#9E1938"')


class ValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skill = self.root / "skill"
        (self.skill / "agents").mkdir(parents=True)
        (self.skill / "assets").mkdir()
        (self.skill / "assets/icon.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / "outside.svg").write_text("<svg/>", encoding="utf-8")

    def problems(self, *lines: str) -> list[str]:
        base = ('interface:', '  display_name: "Sample"', '  short_description: "A sample skill"')
        (self.skill / "agents/openai.yaml").write_text(
            "\n".join([*base, *(f"  {line}" for line in lines)]) + "\n", encoding="utf-8")
        found: list = []
        validate_plugin.check_agent_interface(self.skill, found)
        return [problem.message for problem in found]

    def test_icons_and_color_are_optional_and_valid_ones_pass(self) -> None:
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems('icon_small: "./assets/icon.svg"',
                                       'icon_large: "./assets/icon.svg"',
                                       'brand_color: "#9E1938"'), [])

    def test_icon_must_be_a_file_inside_the_skill(self) -> None:
        (self.skill / "assets/link.svg").symlink_to(self.root / "outside.svg")
        for value, reason in (
                ("./assets/missing.svg", "does not exist"),
                ("./assets", "does not exist"),
                ("./../outside.svg", "outside its own directory"),
                ("./assets/link.svg", "outside its own directory"),
                ("assets/icon.svg", "starts with ./"),
                ("https://example.test/icon.svg", "starts with ./"),
                (str(self.skill / "assets/icon.svg"), "starts with ./"),
                ("", "starts with ./")):
            for field in ("icon_small", "icon_large"):
                with self.subTest(field=field, value=value):
                    messages = self.problems(f'{field}: "{value}"')
                    self.assertEqual(len(messages), 1, messages)
                    self.assertIn(f"interface.{field}", messages[0])
                    self.assertIn(reason, messages[0])

    def test_brand_color_is_rrggbb(self) -> None:
        for value in ("", "wine", "9E1938", "#FFF", "#9E19381", "#9E193G", "#9E193880"):
            with self.subTest(value=value):
                messages = self.problems(f'brand_color: "{value}"')
                self.assertEqual(len(messages), 1, messages)
                self.assertIn("#RRGGBB", messages[0])

    def test_unquoted_brand_color_is_a_yaml_comment(self) -> None:
        self.assertEqual(self.problems("brand_color: #9E1938"),
                         ["interface.brand_color must be quoted"])

    def test_manifest_icons_and_color(self) -> None:
        manifest = {"interface": {"composerIcon": "./assets/icon.svg", "logo": "./assets/no.png",
                                  "brandColor": "teal"}}
        found: list = []
        validate_plugin.check_codex_look(self.skill, self.skill / "plugin.json", manifest, found)
        self.assertEqual(len(found), 2)
        self.assertIn("interface.logo", found[0].message)
        self.assertIn("interface.brandColor", found[1].message)

    def test_a_missing_icon_fails_the_whole_repository_check(self) -> None:
        """Both manifests and the plugin's own yaml are read, not only the skills."""
        root = self.root / "repo"
        plugin = root / "plugins/sample"
        for name, text in {
            "scripts/autonom_lib/__init__.py": '__version__ = "1.0.0"\n',
            ".agents/plugins/marketplace.json": json.dumps({"plugins": [
                {"name": "sample", "source": {"path": "./plugins/sample"}}]}),
            ".claude-plugin/marketplace.json": json.dumps({
                "name": "sample", "owner": {"name": "x"},
                "plugins": [{"name": "sample", "source": "./plugins/sample"}]}),
            "plugins/sample/.codex-plugin/plugin.json": json.dumps({
                "name": "sample", "version": "1.0.0", "interface": {"logo": "./no-codex.png"}}),
            "plugins/sample/.claude-plugin/plugin.json": json.dumps({
                "name": "sample", "version": "1.0.0", "icon": "./no-claude.png"}),
            "plugins/sample/agents/openai.yaml": 'interface:\n  icon_small: "./no-yaml.png"\n',
        }.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (plugin / "skills").mkdir()
        messages = [problem.message for problem in validate_plugin.validate(root)]
        self.assertEqual(len(messages), 3, messages)
        for name in ("no-codex.png", "no-claude.png", "no-yaml.png"):
            self.assertTrue(any(name in message for message in messages), name)


class InstallTests(unittest.TestCase):
    def test_install_skills_carries_the_icons(self) -> None:
        with tempfile.TemporaryDirectory(prefix="autonom skills ") as folder:
            for mode in ("--copy", "--link"):
                target = Path(folder) / mode.strip("-")
                subprocess.run(["bash", str(ROOT / "scripts/install_skills.sh"), mode, str(target)],
                               check=True, capture_output=True, timeout=60,
                               env={**os.environ, "HOME": folder})
                installed = sorted(target.iterdir())
                self.assertEqual(len(installed), sum(map(len, CHAPTERS.values())))
                for skill in installed:
                    with self.subTest(mode=mode, skill=skill.name):
                        found: list = []
                        validate_plugin.check_agent_interface(skill, found)
                        self.assertEqual(found, [])
                        self.assertTrue((skill / "assets/icon.svg").is_file())


if __name__ == "__main__":
    unittest.main()
