import pathlib
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

import generate_assets as ga

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestGenerateAssets(unittest.TestCase):
    def test_load_nebula_palette_reads_all_12_tokens(self):
        p = ga.load_nebula_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        full = ga.load_full_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        self.assertEqual(
            set(p["base"].keys()),
            {"background", "surface", "overlay", "muted", "subtle", "text"},
        )
        self.assertEqual(
            set(p["accent"].keys()),
            {"love", "gold", "rose", "pine", "foam", "iris"},
        )
        self.assertEqual(p["base"]["background"], full["base"]["background"])
        self.assertEqual(p["accent"]["rose"], full["accent"]["rose"])

    def test_load_nebula_palette_rejects_missing_or_bad_hex(self):
        with tempfile.TemporaryDirectory() as td:
            bad = pathlib.Path(td) / "palette.yaml"
            bad.write_text("base:\n  background:\n    hex: not-a-hex\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                ga.load_nebula_palette(bad)

    def test_xml_escaping_and_valid_xml(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        sample = {
            "slug": "test-card",
            "badge": "A & B ↗",
            "accent_key": "iris",
            "lines": ["Line with & <chars>", "Second line > fine", "Third bold line"],
            "pills": [("VS Code", "iris"), ("C++", "foam")],
        }
        svg = ga.render_layer_card(sample, "dark", nebula)
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["role"], "img")
        self.assertIn("aria-labelledby", root.attrib)

    def test_hero_dark_and_light_contract(self):
        nebula = ga.load_full_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        for mode, bg in [("dark", nebula["base"]["background"]), ("light", nebula["dawn"]["background"])]:
            svg = ga.render_hero(mode, nebula)
            root = ET.fromstring(svg)
            self.assertEqual((root.attrib["width"], root.attrib["height"]), ("860", "270"))
            self.assertIn(bg, svg)
            self.assertIn("prefers-reduced-motion", svg)
            self.assertIn("~/dotfiles — wezterm", svg)
            self.assertIn("chezmoi status --summary", svg)

    def test_layer_cards_pills_fit_within_card(self):
        nebula = ga.load_nebula_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        self.assertEqual(len(ga.LAYERS), 4)
        for layer in ga.LAYERS:
            for mode in ("dark", "light"):
                svg = ga.render_layer_card(layer, mode, nebula)
                root = ET.fromstring(svg)
                self.assertEqual((root.attrib["width"], root.attrib["height"]), ("412", "148"))
                pill_rects = [
                    r
                    for r in root.iter("{http://www.w3.org/2000/svg}rect")
                    if r.attrib.get("height") == "21"
                ]
                self.assertEqual(len(pill_rects), len(layer["pills"]))
                for r in pill_rects:
                    right = float(r.attrib["x"]) + float(r.attrib["width"])
                    self.assertLessEqual(
                        right, 394.0, f"Pill overflow in {layer['slug']}-{mode}: {right}"
                    )

    def test_palette_light_preserves_nebula_hexes_with_swatch_borders(self):
        nebula = ga.load_full_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        for mode, frame_bg in [("dark", nebula["base"]["background"]), ("light", nebula["dawn"]["background"])]:
            svg = ga.render_palette_card(mode, nebula)
            root = ET.fromstring(svg)
            self.assertEqual((root.attrib["width"], root.attrib["height"]), ("860", "214"))
            self.assertIn(frame_bg, svg)
            for group in ("base", "accent"):
                for hex_val in nebula[group].values():
                    self.assertIn(hex_val, svg)
            if mode == "light":
                self.assertIn(f'stroke="{nebula["dawn"]["iris_border"]}" stroke-opacity="0.24"', svg)

    def test_social_preview_contract(self):
        nebula = ga.load_full_palette(REPO_ROOT / "home/dot_config/colors/palette.yaml")
        svg = ga.render_social_preview(nebula)
        root = ET.fromstring(svg)
        self.assertEqual((root.attrib["width"], root.attrib["height"]), ("1280", "640"))
        self.assertIn("GlazeWM workspace indicator pills", svg)
        for hex_val in nebula["accent"].values():
            self.assertIn(hex_val, svg)

    def test_social_preview_png_dimensions(self):
        png_path = REPO_ROOT / ".github/assets/social-preview.png"
        self.assertTrue(png_path.is_file(), "Missing .github/assets/social-preview.png")
        from PIL import Image

        with Image.open(png_path) as img:
            self.assertEqual(img.size, (1280, 640))

    def test_palette_identity_recognizes_all_presets(self):
        expected = {
            "catppuccin-mocha.yaml": ("Catppuccin Mocha", "catppuccin · mocha", "catppuccin · latte"),
            "coastal-meadow.yaml": ("Coastal Meadow", "coastal · meadow", "coastal · dawn"),
            "everforest-dark.yaml": ("Everforest Dark", "everforest · dark", "everforest · light"),
            "gruvbox-dark.yaml": ("Gruvbox Dark", "gruvbox · dark", "gruvbox · light"),
            "kanagawa-wave.yaml": ("Kanagawa Wave", "kanagawa · wave", "kanagawa · lotus"),
            "nord.yaml": ("Nord", "nord · polar", "nord · snow"),
            "paper-minimal.yaml": ("Paper Minimal", "paper · minimal", "paper · minimal"),
            "rose-pine-nebula.yaml": ("Rosé Pine × Nebula", "rose-pine · nebula", "rose-pine · dawn"),
            "tokyo-night.yaml": ("Tokyo Night", "tokyo-night · dark", "tokyo-night · day"),
        }
        presets_dir = REPO_ROOT / "home/dot_config/colors/palettes"
        for filename, want in expected.items():
            p = ga.load_full_palette(presets_dir / filename)
            self.assertEqual(ga._palette_identity(p), want)

    def test_generate_all_writes_13_deterministic_svgs(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_root = pathlib.Path(td)
            (tmp_root / "home/dot_config/colors").mkdir(parents=True)
            (tmp_root / "home/dot_config/colors/palette.yaml").write_text(
                (REPO_ROOT / "home/dot_config/colors/palette.yaml").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            paths1 = ga.generate_all(tmp_root)
            snap1 = {p.relative_to(tmp_root).as_posix(): p.read_bytes() for p in paths1}
            paths2 = ga.generate_all(tmp_root)
            snap2 = {p.relative_to(tmp_root).as_posix(): p.read_bytes() for p in paths2}
            self.assertEqual(len(paths1), 13)
            self.assertEqual(snap1, snap2)
            for content in snap1.values():
                ET.fromstring(content.decode("utf-8"))


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    def test_no_legacy_patterns(self):
        self.assertNotIn("via.placeholder.com", self.readme)
        self.assertNotIn("for-the-badge", self.readme)
        for line in self.readme.splitlines():
            if line.startswith("## "):
                self.assertTrue(
                    all(ord(ch) < 128 for ch in line),
                    f"Non-ASCII/emoji found in heading: {line!r}",
                )

    def test_all_12_svgs_embedded_with_picture_dark_light(self):
        basenames = [
            "assets/hero",
            "assets/layers/terminal-shell",
            "assets/layers/editors-ai",
            "assets/layers/wm-desktop",
            "assets/layers/browser-chat",
            "assets/palette",
        ]
        for base in basenames:
            dark_ref = f"./{base}-dark.svg"
            light_ref = f"./{base}-light.svg"
            self.assertIn(f'media="(prefers-color-scheme: dark)" srcset="{dark_ref}"', self.readme)
            self.assertIn(f'media="(prefers-color-scheme: light)" srcset="{light_ref}"', self.readme)
            self.assertTrue((REPO_ROOT / f"{base}-dark.svg").is_file())
            self.assertTrue((REPO_ROOT / f"{base}-light.svg").is_file())

    def test_all_local_links_resolve(self):
        attr_paths = re.findall(r'(?:srcset|src|href)="(\./[^"#?]+)"', self.readme)
        md_paths = re.findall(r'\]\((\./[^)#?]+)\)', self.readme)
        all_paths = attr_paths + md_paths
        self.assertGreater(len(all_paths), 15)
        for rel in all_paths:
            target = (REPO_ROOT / rel[2:]).resolve()
            self.assertTrue(target.exists(), f"Broken local link in README.md: {rel}")

    def test_required_sections_and_operational_details_preserved(self):
        required = [
            "## Environment",
            "## Color System",
            "## Bootstrap",
            "## Reference",
            "bootstrap.ps1 -DryRun",
            "bootstrap.ps1 -LockedPackages",
            "chezmoi",
            "<details>",
            "Full Inventory",
            "Keybindings",
            "Manual Restore",
            "Windhawk",
            "VencordInstallerCli",
            "Niivu",
            "python scripts/generate_assets.py",
        ]
        for token in required:
            self.assertIn(token, self.readme, f"Missing required content in README.md: {token}")
        self.assertNotIn("| iex", self.readme.lower(), "Install documentation must allow inspection before execution")

    def test_workflow_avoids_broken_chezmoi_cd_chaining(self):
        self.assertNotIn("chezmoi cd &&", self.readme)
        self.assertIn("chezmoi source-path", self.readme)

    def test_shields_badge_urls_are_ascii_and_encoded(self):
        urls = re.findall(r'https://img\.shields\.io/badge/[^")\s]+', self.readme)
        self.assertGreaterEqual(len(urls), 4)
        for url in urls:
            self.assertTrue(url.isascii(), f"Non-ASCII char in shields.io URL: {url}")
            path_part = url.split("?", 1)[0]
            self.assertNotIn("+", path_part, f"Unencoded '+' in shields.io URL path: {url}")


