import math
import unittest

from viewport_math import view_rect, zoom_at


class ViewportMath(unittest.TestCase):
    def assertValuesAlmostEqual(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for actual_value, expected_value in zip(actual, expected):
            self.assertAlmostEqual(actual_value, expected_value)

    def test_view_rect_fits_image_and_preserves_aspect_ratio(self):
        rect = view_rect(800, 600, 1600, 1200, 1, 0, 0)
        self.assertValuesAlmostEqual(rect, (0, 0, 800, 600))

        rect = view_rect(800, 600, 1600, 1200, 1, 100, -100)
        self.assertValuesAlmostEqual(rect, (0, 0, 800, 600))

        rect = view_rect(800, 600, 400, 200, 1, 0, 0)
        self.assertValuesAlmostEqual(rect, (0, 100, 800, 400))

        rect = view_rect(800, 600, 300, 600, 1, 0, 0)
        self.assertValuesAlmostEqual(rect, (250, 0, 300, 600))
        self.assertAlmostEqual(rect[2] / rect[3], 300 / 600)

    def test_fitted_axis_ignores_offsets_while_overflowing_axis_clamps(self):
        rect = view_rect(800, 600, 1600, 800, 1.25, 200, 75)
        self.assertValuesAlmostEqual(rect, (0, 50, 1000, 500))

        rect = view_rect(800, 600, 1600, 800, 1.25, -200, -75)
        self.assertValuesAlmostEqual(rect, (-200, 50, 1000, 500))

        rect = view_rect(800, 600, 400, 800, 1.2, 100, 100)
        self.assertValuesAlmostEqual(rect, (220, 0, 360, 720))

    def test_image_that_fits_is_centered_in_both_directions(self):
        rect = view_rect(800, 600, 400, 200, 0.5, 100, -75)
        self.assertValuesAlmostEqual(rect, (200, 200, 400, 200))

    def test_zoom_at_preserves_pointer_anchor_when_unclamped(self):
        viewport = (800, 600)
        image = (1600, 1200)
        old_zoom = 1.5
        old_dx, old_dy = 40, -30
        new_zoom = 2.0
        px, py = 300, 200

        old_x, old_y, old_w, old_h = view_rect(
            *viewport, *image, old_zoom, old_dx, old_dy
        )
        new_dx, new_dy = zoom_at(
            *viewport, *image, old_zoom, old_dx, old_dy, new_zoom, px, py
        )
        new_x, new_y, new_w, new_h = view_rect(
            *viewport, *image, new_zoom, new_dx, new_dy
        )

        self.assertAlmostEqual((px - old_x) / old_w, (px - new_x) / new_w)
        self.assertAlmostEqual((py - old_y) / old_h, (py - new_y) / new_h)

    def test_zoom_at_uses_centered_position_for_an_axis_that_fits(self):
        new_dx, new_dy = zoom_at(
            800, 600, 1600, 1200, 1, 999, -999, 2, 100, 120
        )
        self.assertValuesAlmostEqual((new_dx, new_dy), (300, 180))
        self.assertValuesAlmostEqual(
            view_rect(800, 600, 1600, 1200, 2, new_dx, new_dy),
            (-100, -120, 1600, 1200),
        )

    def test_zoom_at_clamps_to_viewport_edges(self):
        viewport = (800, 600)
        image = (1600, 1200)

        new_dx, new_dy = zoom_at(
            *viewport, *image, 2, 400, 300, 1.5, 40, 20
        )
        self.assertValuesAlmostEqual((new_dx, new_dy), (200, 150))
        self.assertValuesAlmostEqual(
            view_rect(*viewport, *image, 1.5, new_dx, new_dy),
            (0, 0, 1200, 900),
        )

        new_dx, new_dy = zoom_at(
            *viewport, *image, 2, -400, -300, 1.5, 790, 590
        )
        self.assertValuesAlmostEqual((new_dx, new_dy), (-200, -150))
        self.assertValuesAlmostEqual(
            view_rect(*viewport, *image, 1.5, new_dx, new_dy),
            (-400, -300, 1200, 900),
        )

    def test_zoom_at_centers_axes_that_no_longer_overflow(self):
        viewport = (800, 600)
        image = (1600, 1200)

        new_dx, new_dy = zoom_at(
            *viewport, *image, 2, 400, -300, 0.5, 50, 550
        )
        self.assertEqual((new_dx, new_dy), (0.0, 0.0))
        self.assertValuesAlmostEqual(
            view_rect(*viewport, *image, 0.5, new_dx, new_dy),
            (200, 150, 400, 300),
        )

    def test_view_rect_rejects_invalid_inputs(self):
        valid = [800, 600, 1600, 1200, 1.0, 0.0, 0.0]
        positive_indices = (0, 1, 2, 3, 4)
        finite_indices = (5, 6)

        for index in positive_indices:
            for invalid in (0, -1, math.nan, math.inf, -math.inf, True, "1", None):
                args = list(valid)
                args[index] = invalid
                with self.subTest(index=index, invalid=invalid), self.assertRaises(ValueError):
                    view_rect(*args)
        for index in finite_indices:
            for invalid in (math.nan, math.inf, -math.inf, True, "0", None):
                args = list(valid)
                args[index] = invalid
                with self.subTest(index=index, invalid=invalid), self.assertRaises(ValueError):
                    view_rect(*args)

        args = list(valid)
        args[0] = 10**400
        with self.assertRaises(ValueError):
            view_rect(*args)

    def test_zoom_at_rejects_invalid_inputs(self):
        valid = [800, 600, 1600, 1200, 1.0, 0.0, 0.0, 2.0, 300.0, 200.0]
        positive_indices = (0, 1, 2, 3, 4, 7)
        finite_indices = (5, 6, 8, 9)

        for index in positive_indices:
            for invalid in (0, -1, math.nan, math.inf, -math.inf, True, "1", None):
                args = list(valid)
                args[index] = invalid
                with self.subTest(index=index, invalid=invalid), self.assertRaises(ValueError):
                    zoom_at(*args)
        for index in finite_indices:
            for invalid in (math.nan, math.inf, -math.inf, True, "0", None):
                args = list(valid)
                args[index] = invalid
                with self.subTest(index=index, invalid=invalid), self.assertRaises(ValueError):
                    zoom_at(*args)


if __name__ == "__main__":
    unittest.main()
