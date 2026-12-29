import datetime as dt
import pathlib
import tempfile
import unittest
import tariff_sync as t

def row(gln, code, note, price, start="2027-01-01T00:00:00", end=None):
    data={"GLN_Number":gln,"ChargeType":"D03","ChargeTypeCode":code,"ChargeOwner":"TREFOR El-net A/S" if gln==t.DSO else "Energinet","Note":note,"ValidFrom":start,"ValidTo":end}
    data.update({f"Price{i+1}":v for i,v in enumerate(price)})
    return data

def fixture():
    grid=[.1998]*24
    grid[3:6]=[.0666]*3
    grid[17:21]=[.5994]*4
    return [row(t.DSO,"C","Nettarif C",grid), row(t.TSO,"system","Systemtarif",[.049]),row(t.TSO,"net","Nettarif",[.056]),row(t.TSO,"tax","Elafgift",[.008])]

class Tariffs(unittest.TestCase):
    def test_january_matches_official_sheets(self):
        grid, tax = t.monthly(fixture(), dt.date(2027,1,1))
        self.assertAlmostEqual(grid,.4434375)
        self.assertAlmostEqual(tax,.01)
    def test_dst_actual_hours(self):
        rates=[0.1]*24
        rates[2]=1.0
        data=fixture()
        data[0]=row(t.DSO,"C","Nettarif C",rates)
        grid,_=t.monthly(data,dt.date(2027,3,1))
        self.assertAlmostEqual(grid,((.1*743+.9*30)/743+.105)*1.25)
    def test_ambiguous_or_missing_fails(self):
        records=fixture()
        with self.assertRaises(ValueError): t.monthly(records[:-1],dt.date(2027,1,1))
        with self.assertRaises(ValueError): t.monthly(records+[row(t.TSO,"system2","Systemtarif",[.06])],dt.date(2027,1,1))
    def test_ignores_subscriptions_and_wrong_profile(self):
        wrong=row(t.DSO,"C-other","Nettarif C anden",[8]*24)
        abo=row(t.DSO,"C","Abo",[8]*24);abo["ChargeType"]="D01"
        self.assertEqual(t.monthly(fixture(),dt.date(2027,1,1)),t.monthly(fixture()+[wrong,abo],dt.date(2027,1,1)))
    def test_append_only_and_no_requests_when_current(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"tariffs-v1.txt"
            seed=t.HEADER+"\n2027-01,0.44,0.01\n"
            p.write_text(seed)
            def fetch(filters): return [r for r in fixture() if r["GLN_Number"] in filters["GLN_Number"]]
            self.assertEqual(t.update(p,dt.date(2027,3,1),fetch),1)
            self.assertTrue(p.read_text().startswith(seed))
            self.assertEqual(t.update(p,dt.date(2027,3,1),lambda _:self.fail("Unexpected fetch")),0)
            previous=p.read_text()
            with self.assertRaises(ValueError):t.update(p,dt.date(2027,4,1),lambda _:[])
            self.assertEqual(p.read_text(),previous)

if __name__=="__main__":unittest.main()
