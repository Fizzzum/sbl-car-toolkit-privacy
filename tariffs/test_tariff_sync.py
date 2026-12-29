import datetime as dt
from decimal import Decimal as D
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs
from urllib.error import HTTPError
import tariff_sync as t


def fixture(month=t.FIRST):
    def row(price):
        return dict(valid_from="2027-01-01",valid_to=None,price_dkk_kwh=D(price))
    tariffs = {"elafgift":[row(".008")],"systemtarif":[row(".049")],"transmissions_nettarif":[row(".056")]}
    owner = dict(slug=t.SLUG,name=t.NAME,company=t.NAME+" A/S",charge_codes=[dict(code="C",valid_from="2020-01-01")])
    data = {"operators/"+t.SLUG:owner,"tariffs/system":{"tariffs":tariffs}}
    def fetch(path):
        if path in data:
            return data[path]
        query = parse_qs(path.split("?")[1])
        start = dt.date.fromisoformat(query['start'][0])
        assert path.startswith("prices/dk1/trefor-el-net?") and query['unit']==['dkk']
        until = t.next_month(start)
        entries=[]
        stamp=t.midnight(start)
        while stamp<t.midnight(until):
            local=stamp.astimezone(t.ZONE)
            rate=D(".0666" if 3<=local.hour<6 else ".5994" if 17<=local.hour<21 else ".1998")
            total=rate+D("1.113")
            entries.append(dict(hour=local.isoformat(),spot_price=1,grid_tariff=rate,system_tariff=D(".049"),
                                transmission_tariff=D(".056"),electricity_tax=D(".008"),total_excl_vat=total,
                                vat=total/4,total=total*t.VAT))
            stamp+=dt.timedelta(hours=1)
        return dict(zone="dk1",operator=owner,unit="dkk_per_kwh",start=str(start),
                    end=str(until-dt.timedelta(days=1)),prices=entries)
    return fetch


class Tariffs(unittest.TestCase):
    def setUp(self):
        self.fetch=fixture()
        self.table=t.periods(self.fetch)

    def test_january_official(self):
        self.assertEqual(t.monthly(self.fetch,self.table,t.FIRST),t.JANUARY)

    def test_spring_and_autumn(self):
        for month,hours in [(3,743),(10,745)]:
            grid,tax=t.monthly(self.fetch,self.table,dt.date(2027,month,1))
            self.assertEqual(grid,((D(".4434375")*744)+(hours-744)*D(".3048")*t.VAT)/hours)
            self.assertEqual(tax,D(".01"))

    def test_mid_month(self):
        self.table["system_tariff"]=[(t.FIRST,dt.date(2027,6,16),D(".049")),
                                     (dt.date(2027,6,16),dt.date.max,D(".069"))]
        def changed(path):
            result=self.fetch(path)
            for row in result["prices"][360:]:
                row["system_tariff"]+=D(".02")
                row["total_excl_vat"]+=D(".02")
                row["vat"]+=D(".005")
                row["total"]+=D(".025")
            return result
        self.assertEqual(t.monthly(changed,self.table,dt.date(2027,6,1))[0],D(".4559375"))

    def test_invalid_inputs(self):
        for mutate in [lambda d:d.update(unit="ore_per_kwh"),lambda d:d.update(zone="dk2"),
                       lambda d:d["operator"].update(slug="trefor-el-net-oest"),lambda d:d["prices"].pop(),
                       lambda d:d["prices"].__setitem__(1,d["prices"][0]),
                       lambda d:d["prices"][0].update(hour="2027-01-01T00:00:00+02:00"),
                       lambda d:d["prices"][0].update(grid_tariff=None),
                       lambda d:d["prices"][0].update(system_tariff=True),
                       lambda d:d["prices"][0].update(vat=D("NaN")),
                       lambda d:d["prices"][0].update(transmission_tariff=D(".666"))]:
            def bad(path):
                data=fixture()(path)
                mutate(data)
                return data
            with self.assertRaises(ValueError):t.monthly(bad,self.table,t.FIRST)

    def test_missing_and_overlap(self):
        for entries in [[],self.table["system_tariff"]*2]:
            with self.assertRaises(ValueError):t.rates(dict(self.table,system_tariff=entries),t.FIRST)
        self.fetch("operators/"+t.SLUG)["charge_codes"].append(dict(code="other"))
        with self.assertRaises(ValueError):t.periods(self.fetch)

    def test_append_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"tariffs-v1.txt"
            p.write_text(t.HEADER+"\n")
            self.assertEqual(t.update(p,dt.date(2027,1,31),lambda _:self.fail()),0)
            self.assertEqual(t.update(p,dt.date(2027,2,1),self.fetch),1)
            previous=p.read_bytes()
            self.assertEqual(t.update(p,dt.date(2027,3,1),self.fetch),1)
            self.assertTrue(p.read_bytes().startswith(previous))
            previous=p.read_bytes()
            def partial(path):
                if "2027-04" in path:raise ValueError()
                return self.fetch(path)
            with self.assertRaises(ValueError):t.update(p,dt.date(2027,5,1),partial)
            self.assertEqual(p.read_bytes(),previous)

    @patch.dict("os.environ",ELPRISAPI_KEY="test-value")
    @patch("urllib.request.build_opener")
    def test_throttle_no_retry_or_secret(self,opener):
        opener.return_value.open.side_effect=HTTPError("",429,"test-value",{},None)
        with self.assertRaisesRegex(ValueError,"^ElprisAPI HTTP 429$"):t.Source()("operators")
        opener.return_value.open.assert_called_once()

if __name__=="__main__":unittest.main()
