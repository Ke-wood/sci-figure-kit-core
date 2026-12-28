import unittest
from uuid import uuid4
from linked import Book
from methods import prepare_input
from sample_design import align,validate_spec


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.table = dict(id=str(uuid4()),kind="table",name="Counts",layout="Counts",
                          headers=["ID","a","b","c","d","e","f"],rows=[["g","2","3","4","5","6","7"]])
        self.info = dict(id=str(uuid4()),kind="table",name="Meta",layout="SampleInfo",
                         headers=["Sample","Group"],rows=[[s,g] for s,g in zip("fedcba","CCBBAA")])
        self.book = Book(dict(objects=[self.table,self.info],draft=""))
        self.plan = dict(method="deseq2",annotation="none",interval="95% CI",unit="sample",
                         design=dict(sheet=self.info["id"],weights=dict(A=-1,B=.5,C=.5)))

    def test_aligned(self):
        req = prepare_input(self.table,self.plan,items=self.book.items)
        self.assertEqual(req["design"]["samples"],[[s,g] for s,g in zip("abcdef","AABBCC")])
        with self.assertRaises(ValueError):
            align(["ID","B:a","b","c","d","e","f"],self.info)

    def test_bad_ids_and_contrasts(self):
        for rows in (self.info["rows"][:-1],self.info["rows"]+[["a","D"]],self.info["rows"]+[["other","A"]]):
            with self.assertRaises(ValueError):
                align(self.table["headers"],dict(self.info,rows=rows))
        for weights in [dict(A=1,B=0),dict(A=0,B=0),dict(A=-1,B=float("nan"))]:
            with self.assertRaises(ValueError):
                validate_spec(dict(self.plan["design"],weights=weights))

    def test_generate(self):
        from sample_design import sample_rows
        self.assertEqual(sample_rows(["ID","A:s1","s2"]),[["s1","A","",""],["s2","","",""]])
        with self.assertRaises(ValueError):
            sample_rows(["ID","A:s1","B:s1"])

    def test_adjustment(self):
        from sample_design import adjustment
        cells = [dict(Group=g,Subject=p,Batch=b,Age=v) for g,p,b,v in
                 zip("AAABBB","123123","122211","124372")]
        self.assertEqual(adjustment(cells,["Subject"])["Subject"],list("123123"))
        self.assertEqual(adjustment(cells,["Age"])["Age"],[1,2,4,3,7,2])
        with self.assertRaises(ValueError):
            adjustment(cells[:-1],["Subject"])
        with self.assertRaises(ValueError):
            adjustment([dict(r,Batch=r["Group"]) for r in cells],["Batch"])
        with self.assertRaises(ValueError):
            adjustment(cells,["Subject","Age","Batch"])
        with self.assertRaises(ValueError):
            adjustment(cells,["Nonexistent"])

    def test_metadata_dependency(self):
        model = self.book.analysis(self.table["id"],"DE",self.plan)
        plot = self.book.create("graph","Volcano",model)
        key = self.info["id"]
        self.assertEqual(list(self.book.affected(key)),[key,model,plot])
        with self.assertRaises(ValueError):
            self.book.remove(key)
        copy = self.book.copy_branch(key,"Meta copy")
        other, = self.book.models_for(copy)
        self.assertNotEqual(other,model)
        self.assertEqual(self.book.items[other]["source"],self.table["id"])
