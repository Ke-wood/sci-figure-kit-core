import unittest

from clean_values import clean


class CleanValuesTests(unittest.TestCase):
    def test_only_selected_cells_change_in_row_major_order(self):
        cols = ["id", "a", "b", "note"]
        rows = [
            [" x ", " 1 ", " 2 ", " keep "],
            [" y ", " 3 ", " 4 ", " keep "],
            [" z ", " 5 ", " 6 ", " keep "],
        ]
        original = [row[:] for row in rows]

        result, changes = clean(cols, rows, (1, 1, 2, 2))

        self.assertEqual(
            result,
            [
                [" x ", " 1 ", " 2 ", " keep "],
                [" y ", "3", "4", " keep "],
                [" z ", "5", "6", " keep "],
            ],
        )
        self.assertEqual(
            changes,
            [
                (1, 1, " 3 ", "3"),
                (1, 2, " 4 ", "4"),
                (2, 1, " 5 ", "5"),
                (2, 2, " 6 ", "6"),
            ],
        )
        self.assertEqual(rows, original)
        self.assertIsNot(result, rows)
        self.assertIsNot(result[0], rows[0])

    def test_preserves_strings_leading_zeroes_and_empty_cells(self):
        rows = [["0012", "", " 001.50 ", "NA"]]

        result, changes = clean(["a", "b", "c", "d"], rows, (0, 0, 0, 3))

        self.assertEqual(result, [["0012", "", "001.50", "NA"]])
        self.assertEqual(changes, [(0, 2, " 001.50 ", "001.50")])

    def test_trim_false_keeps_surrounding_whitespace(self):
        rows = [["  1,25  ", "  NA  "]]

        result, changes = clean(
            ["a", "b"], rows, (0, 0, 0, 1), trim=False, decimal=True, missing=("NA",)
        )

        self.assertEqual(result, [["  1.25  ", "  NA  "]])
        self.assertEqual(changes, [(0, 0, "  1,25  ", "  1.25  ")])

    def test_fullwidth_only_converts_digits_and_numeric_symbols(self):
        rows = [
            [
                "１２３．４５％",
                "＋００１，５０－２",
                "ＡＢＣ１２（３）",
                "Ａ　Ｂ",
            ]
        ]

        result, changes = clean(
            ["a", "b", "c", "d"], rows, (0, 0, 0, 3), fullwidth=True
        )

        self.assertEqual(
            result,
            [["123.45%", "+001,50-2", "ＡＢＣ12（3）", "Ａ　Ｂ"]],
        )
        self.assertEqual(
            changes,
            [
                (0, 0, "１２３．４５％", "123.45%"),
                (0, 1, "＋００１，５０－２", "+001,50-2"),
                (0, 2, "ＡＢＣ１２（３）", "ＡＢＣ12（3）"),
            ],
        )

    def test_decimal_comma_converts_only_unambiguous_values(self):
        values = [
            "1,25",
            "001,5",
            "-0,125",
            "+12,3456",
            ",5",
            "1,25%",
            "1,25e-3",
            "1,234",
            "12,345",
            "1,234,567",
            "1,234.56",
            "1, 25",
            "1,25 mg",
        ]
        rows = [values]

        result, changes = clean(
            [str(i) for i in range(len(values))],
            rows,
            (0, 0, 0, len(values) - 1),
            decimal=True,
        )

        expected = [
            "1.25",
            "001.5",
            "-0.125",
            "+12.3456",
            ".5",
            "1.25%",
            "1.25e-3",
            "1,234",
            "12,345",
            "1,234,567",
            "1,234.56",
            "1, 25",
            "1,25 mg",
        ]
        self.assertEqual(result, [expected])
        self.assertEqual(len(changes), 7)

    def test_fullwidth_and_decimal_work_together(self):
        rows = [["１２３，４５", "１２３，４５６"]]

        result, changes = clean(
            ["a", "b"], rows, (0, 0, 0, 1), fullwidth=True, decimal=True
        )

        self.assertEqual(result, [["123.45", "123,456"]])
        self.assertEqual(
            changes,
            [
                (0, 0, "１２３，４５", "123.45"),
                (0, 1, "１２３，４５６", "123,456"),
            ],
        )

    def test_missing_markers_are_explicit_and_exact(self):
        rows = [["NA", "na", "N/A", "NA extra", "NaN", "null", "-", ""]]

        result, changes = clean(
            [str(i) for i in range(8)],
            rows,
            (0, 0, 0, 7),
            missing=("NA", "N/A", "-"),
        )

        self.assertEqual(
            result,
            [["", "na", "", "NA extra", "NaN", "null", "", ""]],
        )
        self.assertEqual(
            changes,
            [
                (0, 0, "NA", ""),
                (0, 2, "N/A", ""),
                (0, 6, "-", ""),
            ],
        )

    def test_missing_matching_uses_trimmed_or_cleaned_value(self):
        rows = [["  NA  ", "－", "１２３", "1,25", "1.25"]]

        result, changes = clean(
            ["a", "b", "c", "d", "e"],
            rows,
            (0, 0, 0, 4),
            fullwidth=True,
            decimal=True,
            missing=("NA", "-", "123", "1,25", "1.25"),
        )

        self.assertEqual(result, [["", "", "", "", ""]])
        self.assertEqual(
            changes,
            [
                (0, 0, "  NA  ", ""),
                (0, 1, "－", ""),
                (0, 2, "１２３", ""),
                (0, 3, "1,25", ""),
                (0, 4, "1.25", ""),
            ],
        )

    def test_rejects_invalid_rectangles(self):
        cols, rows = ["a", "b"], [["1", "2"]]

        for rect in ((0, 0, 0), (-1, 0, 0, 0), (1, 0, 1, 0), (0, 0, 0, 2)):
            with self.subTest(rect=rect), self.assertRaises(ValueError):
                clean(cols, rows, rect)


if __name__ == "__main__":
    unittest.main()
