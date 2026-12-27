import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl

from external_reader import read_grid


class ExternalReaderTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def write_table(self, name, rows, *, encoding="utf-8", delimiter=","):
        path = self.root / name
        with path.open("w", encoding=encoding, newline="") as stream:
            csv.writer(
                stream,
                delimiter=delimiter,
                lineterminator="\n",
            ).writerows(rows)
        return path

    def write_workbook(self, name, sheets):
        path = self.root / name
        workbook = openpyxl.Workbook()
        for index, (title, rows) in enumerate(sheets.items()):
            sheet = workbook.active if index == 0 else workbook.create_sheet()
            sheet.title = title
            for row in rows:
                sheet.append(row)
        workbook.save(path)
        workbook.close()
        return path

    def source_state(self, path):
        return path.read_bytes(), path.stat().st_mtime_ns

    def assert_source_unchanged(self, path, state):
        content, modified = state
        self.assertEqual(path.read_bytes(), content)
        self.assertEqual(path.stat().st_mtime_ns, modified)

    def read_unchanged(self, path, *args, **kwargs):
        state = self.source_state(path)
        result = read_grid(path, *args, **kwargs)
        self.assert_source_unchanged(path, state)
        return result

    def assert_read_value_error(self, path, *args, **kwargs):
        state = self.source_state(path)
        with self.assertRaises(ValueError):
            read_grid(path, *args, **kwargs)
        self.assert_source_unchanged(path, state)

    def test_utf8_bom_quoted_csv_as_wide_column_table(self):
        rows = [
            ["Sample", "Control", "Treatment", "Note"],
            ["A,1", "1.5", "2.5", 'say "hi"'],
            ["B", "3", "4", "plain"],
        ]
        path = self.write_table("wide.csv", rows, encoding="utf-8-sig")
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b'"A,1"', raw)
        self.assertIn(b'"say ""hi"""', raw)

        cols, data = self.read_unchanged(path, "Column")

        self.assertEqual(cols, rows[0])
        self.assertEqual(data, rows[1:])

    def test_gb18030_csv(self):
        rows = [
            ["组别", "数值"],
            ["对照", "1.5"],
            ["处理", "2.5"],
        ]
        path = self.write_table("gb18030.csv", rows, encoding="gb18030")

        cols, data = self.read_unchanged(path, "Column", encoding="gb18030")

        self.assertEqual(cols, rows[0])
        self.assertEqual(data, rows[1:])

    def test_tsv_with_header(self):
        rows = [
            ["Sample", "Value", "Group"],
            ["A", "1.5", "Control"],
            ["B", "2.5", "Treatment"],
        ]
        path = self.write_table("table.tsv", rows, delimiter="\t")

        cols, data = self.read_unchanged(
            path,
            "Column",
            delimiter="\t",
        )

        self.assertEqual(cols, rows[0])
        self.assertEqual(data, rows[1:])

    def test_headerless_table_uses_current_headers(self):
        rows = [
            ["A", "1", "2", "3"],
            ["B", "4", "5", "6"],
        ]
        current_headers = ["Sample", "Gene 1", "Gene 2", "Gene 3"]
        path = self.write_table("headerless.csv", rows)

        cols, data = self.read_unchanged(
            path,
            "Column",
            first_header=False,
            current_headers=current_headers,
        )

        self.assertEqual(cols, current_headers)
        self.assertEqual(data, rows)

    def test_duplicate_header_names_are_rejected(self):
        path = self.write_table(
            "duplicate.csv",
            [
                ["Group", "Value", "Value"],
                ["A", "1", "2"],
            ],
        )

        self.assert_read_value_error(path, "Column")

    def test_xlsx_uses_requested_worksheet(self):
        path = self.write_workbook(
            "selected.xlsx",
            {
                "Summary": [["Wrong"], ["sheet"]],
                "Data": [
                    ["Sample", "A", "B", "C"],
                    ["one", 1, 2.5, "note"],
                ],
            },
        )

        cols, data = self.read_unchanged(path, "Column", sheet="Data")

        self.assertEqual(cols, ["Sample", "A", "B", "C"])
        self.assertEqual(data, [["one", "1", "2.5", "note"]])

    def test_xlsx_formula_is_rejected(self):
        path = self.write_workbook(
            "formula.xlsx",
            {
                "Data": [
                    ["A", "B", "Total"],
                    [1, 2, "=SUM(A2:B2)"],
                ],
            },
        )

        self.assert_read_value_error(path, "Column", sheet="Data")

    def test_xlsx_error_value_is_rejected(self):
        path = self.write_workbook(
            "error.xlsx",
            {
                "Data": [
                    ["A", "B", "Status"],
                    [1, 2, "#DIV/0!"],
                ],
            },
        )

        self.assert_read_value_error(path, "Column", sheet="Data")

    def test_xlsx_missing_worksheet_is_rejected(self):
        path = self.write_workbook(
            "missing-sheet.xlsx",
            {
                "Data": [
                    ["Sample", "Value"],
                    ["A", 1],
                ],
            },
        )

        self.assert_read_value_error(path, "Column", sheet="Missing")


if __name__ == "__main__":
    unittest.main()
