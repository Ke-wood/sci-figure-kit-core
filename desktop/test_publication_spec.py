import math
import unittest

from publication_spec import pixel_size, validate_publication


class PublicationTestCase(unittest.TestCase):
    def assertChineseValueError(self, function, *args):
        with self.assertRaises(ValueError) as caught:
            function(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")


class ValidatePublicationTests(PublicationTestCase):
    def test_accepts_empty_and_partial_specs(self):
        self.assertIsNone(validate_publication({}))
        validate_publication({"font_pt": 10})
        validate_publication({"stroke_pt": 1.25})
        validate_publication({"dpi": 300})
        validate_publication({"family": "DejaVu Serif"})
        validate_publication({"width_mm": 183, "height_mm": 120})

    def test_accepts_inclusive_boundaries(self):
        validate_publication({
            "width_mm": 50,
            "height_mm": 40,
            "font_pt": 5,
            "stroke_pt": 0.2,
            "dpi": 150,
            "family": "Arial",
        })
        validate_publication({
            "width_mm": 300.0,
            "height_mm": 360.0,
            "font_pt": 22.0,
            "stroke_pt": 4,
            "dpi": 300,
            "family": "Microsoft YaHei",
        })

    def test_accepts_every_allowed_dpi_and_family(self):
        for dpi in (150, 300, 600, 1200):
            with self.subTest(dpi=dpi):
                validate_publication({"dpi": dpi})
        for family in (
            "Arial",
            "Times New Roman",
            "DejaVu Sans",
            "DejaVu Serif",
            "Microsoft YaHei",
        ):
            with self.subTest(family=family):
                validate_publication({"family": family})

    def test_rejects_non_dict_and_unknown_keys(self):
        for spec in (None, [], "spec", 1, ()):
            with self.subTest(spec=spec):
                self.assertChineseValueError(validate_publication, spec)
        for spec in (
            {"unknown": 1},
            {1: "value"},
            {"DPI": 300},
            {"width_mm": 100, "height_mm": 80, "extra": True},
        ):
            with self.subTest(spec=spec):
                self.assertChineseValueError(validate_publication, spec)

    def test_requires_width_and_height_together(self):
        for spec in (
            {"width_mm": 100},
            {"height_mm": 80},
            {"width_mm": 100, "font_pt": 10},
            {"height_mm": 80, "dpi": 300},
        ):
            with self.subTest(spec=spec):
                self.assertChineseValueError(validate_publication, spec)

    def test_rejects_out_of_range_dimensions_and_typography(self):
        invalid = (
            {"width_mm": 49.999, "height_mm": 80},
            {"width_mm": 300.001, "height_mm": 80},
            {"width_mm": 100, "height_mm": 39.999},
            {"width_mm": 100, "height_mm": 360.001},
            {"font_pt": 4.999},
            {"font_pt": 22.001},
            {"stroke_pt": 0.199},
            {"stroke_pt": 4.001},
        )
        for spec in invalid:
            with self.subTest(spec=spec):
                self.assertChineseValueError(validate_publication, spec)

    def test_rejects_bool_non_numeric_and_non_finite_values(self):
        invalid_numbers = (
            True,
            False,
            "10",
            None,
            [],
            {},
            math.nan,
            math.inf,
            -math.inf,
        )
        for value in invalid_numbers:
            cases = (
                {"width_mm": value, "height_mm": 80},
                {"width_mm": 100, "height_mm": value},
            )
            for spec in cases:
                with self.subTest(value=value, spec=spec):
                    self.assertChineseValueError(validate_publication, spec)
            for key in ("font_pt", "stroke_pt"):
                with self.subTest(value=value, key=key):
                    self.assertChineseValueError(
                        validate_publication,
                        {key: value},
                    )

    def test_rejects_invalid_dpi(self):
        for value in (True, False, 150.0, 300.0, "300", None, 0, 144, 200, 900):
            with self.subTest(value=value):
                self.assertChineseValueError(
                    validate_publication,
                    {"dpi": value},
                )

    def test_rejects_invalid_family(self):
        for value in (
            None,
            123,
            "",
            "arial",
            "Arial ",
            "SimHei",
            "Times New Roman Bold",
        ):
            with self.subTest(value=value):
                self.assertChineseValueError(
                    validate_publication,
                    {"family": value},
                )

    def test_validates_pixel_limit_for_dimensions(self):
        validate_publication({
            "width_mm": 300,
            "height_mm": 360,
            "dpi": 300,
        })
        validate_publication({"width_mm": 183, "height_mm": 120})
        self.assertChineseValueError(
            validate_publication,
            {"width_mm": 300, "height_mm": 360, "dpi": 600},
        )


class PixelSizeTests(PublicationTestCase):
    def test_defaults_to_300_dpi_and_floors(self):
        self.assertEqual(pixel_size(100, 80), (1181, 944))
        self.assertEqual(pixel_size(100, 80, 300), (1181, 944))
        self.assertEqual(pixel_size(127, 101.6, 300), (1500, 1200))
        self.assertEqual(pixel_size(100, 80, 150), (590, 472))
        self.assertEqual(pixel_size(100, 80, 600), (2362, 1889))

    def test_allows_exactly_forty_million_pixels(self):
        width_mm = 4000 * 25.4 / 1200
        height_mm = 10000 * 25.4 / 1200
        self.assertEqual(
            pixel_size(width_mm, height_mm, 1200),
            (4000, 10000),
        )

    def test_rejects_more_than_forty_million_pixels(self):
        self.assertChineseValueError(
            pixel_size,
            84.7,
            211.66666666666666,
            1200,
        )
        self.assertChineseValueError(pixel_size, 300, 300, 600)

    def test_rejects_invalid_dimensions_and_dpi(self):
        for width_mm, height_mm in (
            (49.9, 80),
            (300.1, 80),
            (100, 39.9),
            (100, 360.1),
            (True, 80),
            (100, False),
            ("100", 80),
            (100, None),
            (math.nan, 80),
            (100, math.inf),
        ):
            with self.subTest(width_mm=width_mm, height_mm=height_mm):
                self.assertChineseValueError(
                    pixel_size,
                    width_mm,
                    height_mm,
                )
        for dpi in (True, False, 300.0, "300", None, 144, 900):
            with self.subTest(dpi=dpi):
                self.assertChineseValueError(pixel_size, 100, 80, dpi)


if __name__ == "__main__":
    unittest.main()
