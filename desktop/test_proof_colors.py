import unittest

import proof_colors
from proof_colors import color_risks


class ColorRisksTests(unittest.TestCase):
    def assertChineseValueError(self, callback, *args):
        with self.assertRaises(ValueError) as caught:
            callback(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")

    def test_empty_and_clean_palettes_return_no_risks(self):
        self.assertEqual(color_risks({}), [])
        self.assertEqual(
            color_risks({"黑": "#000000", "蓝": "#0072B2"}),
            [],
        )

    def test_rejects_invalid_palette_groups_and_colors(self):
        for colors in (None, [], "palette", 3):
            with self.subTest(colors=colors):
                self.assertChineseValueError(color_risks, colors)

        invalid = (
            {1: "#123456"},
            {"": "#123456"},
            {"   ": "#123456"},
            {"换行\n组": "#123456"},
            {"组": "#123"},
            {"组": "123456"},
            {"组": "#12345g"},
            {"组": None},
        )
        for colors in invalid:
            with self.subTest(colors=colors):
                self.assertChineseValueError(color_risks, colors)

    def test_reports_case_insensitive_identical_colors_with_names(self):
        warnings = color_risks({"甲": "#1A2b3C", "乙": "#1a2B3c"})

        self.assertEqual(len(warnings), 1)
        self.assertIn("相同颜色", warnings[0])
        self.assertIn("甲", warnings[0])
        self.assertIn("乙", warnings[0])
        self.assertIn("#1a2b3c", warnings[0])

    def test_reports_low_white_background_contrast_with_names(self):
        warnings = color_risks({"浅黄": "#ffff00", "黑": "#000000"})

        self.assertEqual(len(warnings), 1)
        self.assertIn("低白底对比", warnings[0])
        self.assertIn("浅黄", warnings[0])
        self.assertIn("#ffff00", warnings[0])
        self.assertIn("3.0:1", warnings[0])
        self.assertNotIn("黑 #000000", warnings[0])

    def test_reports_close_grayscale_tones_with_names(self):
        warnings = color_risks({"灰甲": "#777777", "灰乙": "#808080"})

        gray_warnings = [
            warning for warning in warnings if "灰阶接近" in warning
        ]
        self.assertEqual(len(gray_warnings), 1)
        self.assertIn("灰甲", gray_warnings[0])
        self.assertIn("灰乙", gray_warnings[0])
        self.assertIn("0.080", gray_warnings[0])

    def test_reports_known_red_green_confusion_pair(self):
        warnings = color_risks({"红组": "#d62728", "绿组": "#2ca02c"})

        self.assertEqual(len(warnings), 1)
        self.assertIn("红绿色觉模拟接近", warnings[0])
        self.assertIn("红组", warnings[0])
        self.assertIn("绿组", warnings[0])
        self.assertIn("绿色盲", warnings[0])
        self.assertIn("0.120", warnings[0])

    def test_all_risk_types_are_bounded_and_large_input_is_noted(self):
        colors = {
            "同色甲": "#123456",
            "同色乙": "#123456",
            "浅色": "#ffff00",
            "灰甲": "#777777",
            "灰乙": "#808080",
            "红组": "#d62728",
            "绿组": "#2ca02c",
        }
        for index in range(15):
            value = 16 + index * 13
            colors[f"扩展{index:02d}"] = (
                f"#{value:02x}{(value + 37) % 256:02x}{(value + 91) % 256:02x}"
            )

        warnings = color_risks(colors)

        self.assertLessEqual(len(warnings), proof_colors.MAX_RISKS)
        self.assertLessEqual(len(warnings), 6)
        joined = "\n".join(warnings)
        for expected in (
            "相同颜色",
            "低白底对比",
            "灰阶接近",
            "红绿色觉模拟接近",
            "仅覆盖前 16 组",
        ):
            self.assertIn(expected, joined)
        self.assertIn("同色甲", joined)
        self.assertIn("同色乙", joined)
        self.assertIn("灰甲", joined)
        self.assertIn("灰乙", joined)

    def test_documents_matrix_sources_and_non_certification(self):
        documentation = proof_colors.__doc__ or ""
        for expected in (
            "Machado",
            "2009",
            "IEC 61966-2-1",
            "WCAG 2.1",
            "非认证",
            "经验阈值",
        ):
            self.assertIn(expected, documentation)


if __name__ == "__main__":
    unittest.main()
