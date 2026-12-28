import unittest
from linked import Book
from layout_model import add_panel,new_layout,grid_panels,validate_layout


class LayoutLinks(unittest.TestCase):
    def test_copy_independent(self):
        book = Book(dict(rows=[["A","1"],["A","2"]],draft="",error="SD",points=True))
        table,graph,_ = book.items
        uid = book.create("layout","Page")
        book.change(uid,panels=add_panel(book.items[uid],graph))
        copy = book.copy(uid,"Copy")
        self.assertEqual(book.layouts_for(graph),[uid,copy])
        book.change(copy,panels=[])
        self.assertEqual(book.layouts_for(graph),[uid])
        book.copy_branch(table,"Another table")
        self.assertEqual(book.layouts_for(graph),[uid])
        self.assertNotIn(uid,book.affected(table))
        self.assertEqual(Book(book.export("")).items,book.items)

    def test_bounds(self):
        model = new_layout()
        for i in range(4):
            model["panels"] = add_panel(model,"g")
        self.assertEqual(len(grid_panels(model,2)),4)
        validate_layout(model,{"g":"graph"})
        for kind in ("layout","table","analysis"):
            with self.assertRaises(ValueError):
                validate_layout(model,{"g":kind})
        for changes in (dict(w=1),dict(y=-5),dict(w=float("nan")),dict(x=180),dict(x=True)):
            with self.assertRaises(ValueError):
                validate_layout(dict(model,panels=[dict(model["panels"][0],**changes)]),{"g":"graph"})
        with self.assertRaises(ValueError):
            validate_layout(dict(model,uniform={"dpi":600}),{"g":"graph"})
