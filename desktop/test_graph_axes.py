import unittest

from graph_axes import apply_axis, axis_values, validate_axis


class FakeAxis:
    def __init__(self, limits, scale="linear"):
        self.limits = limits
        self.scale = scale
        self.ticks = None

    def get_xlim(self):
        return self.limits

    def set_xlim(self, low, high):
        self.limits = (low, high)

    def get_xscale(self):
        return self.scale

    def set_xticks(self, ticks):
        self.ticks = ticks


class FakeYAxis(FakeAxis):
    def get_ylim(self):
        return self.limits

    def set_ylim(self, low, high):
        self.limits = (low, high)

    def get_yscale(self):
        return self.scale

    def set_yticks(self, ticks):
        self.ticks = ticks


class AxisValidation(unittest.TestCase):
    def test_valid_specs(self):
        for spec, log in (({}, False), ({"min": -1, "max": 2}, False),
                          ({"min": 1, "max": 10, "step": 0.5}, False),
                          ({"min": -1e100, "max": 1e100}, False),
                          ({"min": 1, "max": 10}, True)):
            validate_axis(spec, log)

    def test_invalid_specs(self):
        invalid = (
            (None, False),
            ({"limit": 1}, False),
            ({"min": True}, False),
            ({"max": "1"}, False),
            ({"min": float("nan")}, False),
            ({"max": float("inf")}, False),
            ({"min": 1e101}, False),
            ({"min": 10**101}, False),
            ({"min": 2, "max": 2}, False),
            ({"min": 3, "max": 2}, False),
            ({"step": 0}, False),
            ({"step": -1}, False),
            ({"min": 0}, True),
            ({"max": -1}, True),
            ({"step": 1}, True),
        )
        for spec, log in invalid:
            with self.subTest(spec=spec, log=log), self.assertRaises(ValueError):
                validate_axis(spec, log)


class AxisValues(unittest.TestCase):
    def test_bounds_and_ticks(self):
        self.assertEqual(axis_values({}, 0, 10), (0, 10, None))
        self.assertEqual(axis_values({"min": 2}, 0, 10), (2, 10, None))
        self.assertEqual(
            axis_values({"min": 2, "max": 4.5, "step": 1}, 0, 10),
            (2, 4.5, [2, 3, 4]),
        )
        self.assertEqual(
            axis_values({"max": 3, "step": 1}, 0, 10),
            (0, 3, [0, 1, 2, 3]),
        )

    def test_tick_limit_and_no_float_progress(self):
        with self.assertRaises(ValueError):
            axis_values({"step": 0.01}, 0, 10)
        with self.assertRaises(ValueError):
            axis_values({"step": 1}, 1e16, 1e16 + 10)
        self.assertEqual(axis_values({"step":.1},0,.3)[2][-1],.3)
        self.assertEqual(len(axis_values({"step":1},0,59)[2]),60)

    def test_invalid_final_ranges(self):
        for args in (
            ({}, 1, 1, False),
            ({"min": 10}, 0, 10, False),
            ({"max": 0}, 0, 10, False),
            ({}, 0, 10, True),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                axis_values(*args)


class ApplyAxis(unittest.TestCase):
    def test_apply_bounds_and_ticks(self):
        axis = FakeAxis((0, 10))
        self.assertTrue(apply_axis(axis, "x", {"min": 2, "max": 8}))
        self.assertEqual(axis.limits, (2, 8))
        self.assertIsNone(axis.ticks)

        axis = FakeAxis((0, 10))
        self.assertFalse(apply_axis(axis, "x", {"min": -2, "max": 12}))
        self.assertEqual(axis.limits, (-2, 12))

        axis = FakeAxis((0, 10))
        self.assertFalse(apply_axis(axis, "x", {"step": 2}))
        self.assertEqual(axis.limits, (0, 10))
        self.assertEqual(axis.ticks, [0, 2, 4, 6, 8, 10])

    def test_log_and_inverted_axis(self):
        axis = FakeAxis((1, 1000), scale="log")
        self.assertTrue(apply_axis(axis, "x", {"min": 10, "max": 100}))
        self.assertEqual(axis.limits, (10, 100))
        with self.assertRaises(ValueError):
            apply_axis(axis, "x", {"step": 10})

        axis = FakeAxis((10, 0))
        self.assertTrue(apply_axis(axis, "x", {"min": 2, "max": 8}))
        self.assertEqual(axis.limits, (8, 2))

        axis = FakeYAxis((0, 10))
        self.assertTrue(apply_axis(axis, "y", {"min": 1, "max": 5, "step": 2}))
        self.assertEqual(axis.limits, (1, 5))
        self.assertEqual(axis.ticks, [1, 3, 5])

    def test_invalid_direction(self):
        with self.assertRaises(ValueError):
            apply_axis(FakeAxis((0, 10)), "z", {})


if __name__ == "__main__":
    unittest.main()
