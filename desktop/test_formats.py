import unittest

from sheet_formats import observations


class ColumnLayoutTests(unittest.TestCase):
    def test_expands_columns_and_skips_blank_cells(self):
        table = dict(
            layout="Column",
            headers=["A", "B"],
            rows=[["1", "3"], ["2", ""]],
        )

        self.assertEqual(
            observations(table),
            [["A", "1"], ["B", "3"], ["A", "2"]],
        )

    def test_paired_adds_experimental_unit_row_numbers(self):
        table = dict(
            layout="Column",
            headers=["A", "B"],
            rows=[["1", "3"], ["2", "4"]],
        )

        self.assertEqual(
            observations(table, paired=True),
            [
                ["A", "1", "1"],
                ["B", "3", "1"],
                ["A", "2", "2"],
                ["B", "4", "2"],
            ],
        )

    def test_paired_rejects_incomplete_row(self):
        table = dict(
            layout="Column",
            headers=["A", "B"],
            rows=[["1", "3"], ["2", ""]],
        )

        with self.assertRaises(ValueError):
            observations(table, paired=True)


class GroupedLayoutTests(unittest.TestCase):
    def test_expands_row_factor_and_header_factors(self):
        table = dict(
            layout="Grouped",
            headers=["Factor", "Control", "Treatment"],
            rows=[["A", "1", "2"], ["B", "3", "4"]],
        )

        self.assertEqual(
            observations(table),
            [
                ["A", "Control", "1"],
                ["A", "Treatment", "2"],
                ["B", "Control", "3"],
                ["B", "Treatment", "4"],
            ],
        )


class XYLayoutTests(unittest.TestCase):
    def test_returns_xy_pairs(self):
        table = dict(
            layout="XY",
            headers=["X", "Y"],
            rows=[["1", "2.5"], ["3", "4"]],
        )

        self.assertEqual(
            observations(table),
            [["1", "2.5"], ["3", "4"]],
        )

    def test_rejects_partial_missing_rows(self):
        for row in (["1", ""], ["", "2"]):
            table = dict(layout="XY", headers=["X", "Y"], rows=[row])
            with self.subTest(row=row), self.assertRaises(ValueError):
                observations(table)


class MatrixLayoutTests(unittest.TestCase):
    def test_expands_columns_without_row_labels(self):
        table = dict(
            layout="Matrix",
            headers=["Row", "A", "B"],
            rows=[["r1", "1", "2"], ["r2", "3", "4"]],
        )

        self.assertEqual(
            observations(table),
            [
                ["A", "1"],
                ["B", "2"],
                ["A", "3"],
                ["B", "4"],
            ],
        )

    def test_rejects_duplicate_row_labels(self):
        table = dict(
            layout="Matrix",
            headers=["Row", "A", "B"],
            rows=[["r1", "1", "2"], ["r1", "3", "4"]],
        )

        with self.assertRaises(ValueError):
            observations(table)


class LegacyLayoutTests(unittest.TestCase):
    def test_rows_only_table_skips_fully_blank_rows(self):
        table = {"rows": [["1", "2"], ["", ""], ["3", "4"]]}

        self.assertEqual(
            observations(table),
            [["1", "2"], ["3", "4"]],
        )


class ValidationTests(unittest.TestCase):
    def test_rejects_duplicate_headers(self):
        tables = [
            dict(layout="Column", headers=["A", "A"], rows=[["1", "2"]]),
            dict(
                layout="Grouped",
                headers=["Factor", "A", "A"],
                rows=[["r", "1", "2"]],
            ),
            dict(layout="XY", headers=["X", "X"], rows=[["1", "2"]]),
            dict(
                layout="Matrix",
                headers=["Row", "A", "A"],
                rows=[["r", "1", "2"]],
            ),
        ]

        for table in tables:
            with self.subTest(layout=table["layout"]), self.assertRaises(ValueError):
                observations(table)

    def test_rejects_invalid_values(self):
        tables = [
            dict(layout="Column", headers=["A", "B"], rows=[["x", "1"]]),
            dict(
                layout="Grouped",
                headers=["Factor", "Control", "Treatment"],
                rows=[["A", "1", "x"]],
            ),
            dict(layout="XY", headers=["X", "Y"], rows=[["1", "x"]]),
            dict(
                layout="Matrix",
                headers=["Row", "A", "B"],
                rows=[["r", "1", "x"]],
            ),
            dict(layout="Column", headers=["A", "B"], rows=[["NaN", "1"]]),
            dict(layout="Column", headers=["A", "B"], rows=[["inf", "1"]]),
        ]

        for table in tables:
            with self.subTest(table=table), self.assertRaises(ValueError):
                observations(table)


if __name__ == "__main__":
    unittest.main()
