"""Tariff renewal is exact UTC-day only; no network, storage, or authority."""
import ast,hashlib,json,unittest
from pathlib import Path
from datetime import timezone
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/general26/pilot_stage1_candidate"
class TariffRenewal(unittest.TestCase):
    def test_only_verified_utc_day(self):
        path=BASE/"core/pilot8_native.py"
        fn=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=="date_gate")
        class Day:
            value=""
            @classmethod
            def now(cls,tz):
                if tz is not timezone.utc:raise AssertionError("not UTC")
                return cls
            @classmethod
            def strftime(cls,fmt):
                if fmt!="%Y-%m-%d":raise AssertionError("wrong format")
                return cls.value
        def req(ok,reason):
            if not ok:raise PermissionError(reason)
        env={"datetime":Day,"timezone":timezone,"req":req}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),env)
        Day.value="2026-12-29";env["date_gate"]()
        for day in ("2026-12-27","2026-12-28","2026-12-30"):
            Day.value=day
            with self.assertRaisesRegex(PermissionError,"TARIFF_WINDOW_EXPIRED"):env["date_gate"]()
    def test_exact_native_pin_all_launchers(self):
        path=BASE/"core/pilot8_native.py";pin=hashlib.sha256(path.read_bytes()).hexdigest()
        key=str(path.relative_to(ROOT))
        self.assertEqual(json.loads((BASE/"source_pins.json").read_text())[key],pin)
        for p in (BASE/"launcher.py",BASE/"general26-l4-pilot-t2-lab.yml.example",ROOT/".github/workflows/general26-l4-pilot-t2-lab.yml"):
            src=p.read_text()
            line=next(l.strip() for l in src.splitlines() if l.strip().startswith("PINS="))
            self.assertEqual(ast.literal_eval(line.split("=",1)[1])[key],pin)
        self.assertEqual((BASE/"general26-l4-pilot-t2-lab.yml.example").read_bytes(),(ROOT/".github/workflows/general26-l4-pilot-t2-lab.yml").read_bytes())
if __name__=="__main__":unittest.main()
