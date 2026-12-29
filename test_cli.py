import json
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

SCRIPT = Path(__file__).parent / "correlate.py"
GRAPH = {"a": [], "b": ["a"], "c": ["a", "b"], "d": []}

def event(i, s, seconds, state="DOWN"):
    return {"id": str(i), "service": s,
            "at": f"2026-01-01T00:{seconds//60:02}:{seconds%60:02}Z", "state": state}

class CLI(unittest.TestCase):
    def run_case(self, events, graph=None, window=120, error=None):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "scenario.json"
            p.write_text(json.dumps({"dependencies": GRAPH if graph is None else graph,
                                     "events": events}), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(SCRIPT), str(p), "--window", str(window)],
                                  capture_output=True, text=True, timeout=10)
        if error:
            self.assertEqual(proc.returncode, 2)
            self.assertIn(error, proc.stderr)
            self.assertEqual(proc.stdout, "")
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)
    def test_candidate(self):
        f = self.run_case([event(1,"a",0), event(2,"b",30)])["findings"][-1]
        self.assertEqual(f["assessment"], "HYPOTHESIS")
        self.assertEqual(f["prior_candidates"], [{"service":"a","events":["1"],"lag_seconds":30}])
    def test_independent(self):
        f = self.run_case([event(1,"a",0), event(2,"d",1)])["findings"][-1]
        self.assertEqual(f["assessment"], "UNEXPLAINED")
    def test_multiple(self):
        f = self.run_case([event(1,"a",0),event(2,"b",1),event(3,"c",2)])["findings"][-1]
        self.assertEqual(f["assessment"], "AMBIGUOUS")
        self.assertEqual([c["service"] for c in f["prior_candidates"]],["a","b"])
    def test_simultaneous(self):
        f = self.run_case([event(2,"b",0),event(1,"a",0)])["findings"][-1]
        self.assertEqual(f["assessment"],"AMBIGUOUS")
        self.assertEqual(f["simultaneous"],[{"service":"a","events":["1"]}])
        self.assertEqual(f["prior_candidates"],[])
    def test_recovery_same_timestamp(self):
        f = self.run_case([event(1,"a",0),event(2,"a",30,"UP"),event(3,"b",30)])["findings"][-1]
        self.assertEqual(f["assessment"],"UNEXPLAINED")
    def test_old_active(self):
        f = self.run_case([event(1,"a",0),event(2,"b",121)])["findings"][-1]
        self.assertEqual(f["assessment"],"UNEXPLAINED")
        self.assertEqual(f["older_active"][0]["lag_seconds"],121)
    def test_window_inclusive(self):
        f = self.run_case([event(1,"a",0),event(2,"b",120)])["findings"][-1]
        self.assertEqual(f["assessment"],"HYPOTHESIS")
    def test_repeat_down_no_reset(self):
        f = self.run_case([event(1,"a",0),event(2,"a",119),event(3,"b",121)])
        self.assertEqual(len(f["findings"]),2)
        self.assertEqual(f["findings"][-1]["older_active"][0]["events"],["1"])
    def test_reopened(self):
        f = self.run_case([event(1,"a",0),event(2,"a",2,"UP"),event(3,"a",100),event(4,"b",121)])
        self.assertEqual(f["findings"][-1]["prior_candidates"][0]["events"],["3"])
    def test_duplicate_timezone(self):
        a=event(1,"a",0)
        b=dict(a,at="2025-12-31T21:00:00-03:00")
        r=self.run_case([a,b])
        self.assertEqual((r["unique_events"],r["duplicates"]),(1,1))
    def test_conflicting_id(self):
        self.run_case([event(1,"a",0),event(1,"a",1)],error="ID conflitante")
    def test_status_conflict(self):
        self.run_case([event(1,"a",0),event(2,"a",0,"UP")],error="estados conflitantes")
    def test_duplicate_observation_distinct_ids(self):
        r=self.run_case([event(2,"a",0),event(1,"a",0)])
        self.assertEqual(r["findings"][0]["events"],["1","2"])
    def test_order_deterministic(self):
        rows=[event(1,"a",0),event(2,"b",1),event(3,"c",2)]
        self.assertEqual(self.run_case(rows),self.run_case(rows[::-1]))
    def test_transitive(self):
        rows=[event(1,"a",0),event(2,"c",1)]
        r=self.run_case(rows,{"a":[],"b":["a"],"c":["b"]})
        self.assertEqual(r["findings"][0]["potential_dependents"],["b","c"])
        self.assertEqual(r["findings"][-1]["prior_candidates"][0]["service"],"a")
    def test_graph_cycle(self):
        self.run_case([],{"a":["b"],"b":["a"]},error="cíclica")
    def test_graph_missing(self):
        self.run_case([],{"a":["b"]},error="desconhecida")
    def test_unknown_service(self):
        self.run_case([event(1,"z",0)],error="identidade inválida")
    def test_bad_window(self):
        self.run_case([],window=0,error="janela")
    def test_missing_zone(self):
        self.run_case([dict(event(1,"a",0),at="2026-01-01T00:00:00")],error="fuso")
    def test_bad_state(self):
        self.run_case([event(1,"a",0,"UNKNOWN")],error="estado inválido")
    def test_empty(self):
        r=self.run_case([])
        self.assertEqual(r["findings"],[])
        self.assertEqual(r["unique_events"],0)

if __name__ == "__main__":
    unittest.main()
