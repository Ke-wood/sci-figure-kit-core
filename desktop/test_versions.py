import unittest
from versions import differences


class Align(unittest.TestCase):
    def test_changed_order_and_missing(self):
        columns = ["series","x","mean"]
        a = [columns,["a","0","12"],["b","0","2"],["a","1","3"]]
        b = [columns,["b","0","5"],["a","0","11"],["a","2","4"]]
        rows = differences(a,b)
        self.assertEqual([row[-1] for row in rows[1:]],["-1.0","3.0","—","—"])
        with self.assertRaises(ValueError):
            differences(a,b+b[1:])

    def test_rank_table(self):
        columns = ["Group","median","Q1","Q3"]
        self.assertEqual(differences([columns,["A","2","1","3"]],
                                     [columns,["A","4","1","9"]])[1][-1],"2.0")
        self.assertFalse(differences([columns],[["mean"]]))
