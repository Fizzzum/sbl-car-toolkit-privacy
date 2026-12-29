import datetime as dt
import pathlib
import tempfile
import unittest
from decimal import Decimal
import ok_west as ok


class OkTest(unittest.TestCase):
    def test_table(self):
        heading = "Sidste måneds gennemsnitspris på OK El Højt Forbrug"
        row = " øre/kWh Vis mere Vest for Storebælt 219,29 øre/kWh 219,29 Øst for Storebælt"
        valid = heading+row
        self.assertEqual(ok.price(heading+" med Dansk vindstrøm"+row+valid),Decimal("2.1929"))
        for bad in (valid+valid,valid.replace("Vest","Øst"),valid.replace("219,29","150,01",1)):
            with self.assertRaises(ValueError):
                ok.price(bad)

    def test_year(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d)/"ok.txt"
            path.write_text(ok.HEADER+"\n2026-11,2.1929\n")
            original = path.read_bytes()
            ok.update(path,dt.date(2027,1,1),self.fail)
            with self.assertRaises(ValueError):
                ok.update(path,dt.date(2027,1,6),lambda:Decimal("2.1929"))
            self.assertEqual(path.read_bytes(),original)
            ok.update(path,dt.date(2027,1,7),lambda:Decimal("1.2345"))
            ok.update(path,dt.date(2027,1,8),self.fail)
            self.assertEqual(path.read_bytes(),original+b"2026-12,1.2345\n")
