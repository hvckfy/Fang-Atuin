"""Pure accounting controls; these tests do not start a server or benchmark."""
import unittest
from health import evaluate


class CalibrationControls(unittest.TestCase):
    def result(self, **changes):
        raw=dict(elapsed_ns=1_000_000_000,latency_ns=[100_000]*100,
            connections=10,errors=[],cpu_ns=200_000_000,
            late_ns=[0]*100,blocked_ns=[0]*100,dial_ns=[0]*100)
        raw.update(changes)
        return evaluate(raw,0,1,100,10,100,2,128,128)

    def test_complete_fixed_rate(self):
        value=self.result()
        self.assertTrue(value["valid_for_comparison"])
        self.assertEqual(value["rps"],100)
        self.assertEqual(value["client_blocked_p99_ns"],0)

    def test_slow_offered_rate_and_blocked_are_not_rankable(self):
        too_slow=self.result(elapsed_ns=2_000_000_000)
        self.assertTrue(too_slow["overloaded"])
        self.assertEqual(too_slow["observed_rps"],50)
        self.assertIsNone(too_slow["rps"])
        blocked=self.result(blocked_ns=[20_000_000]*100)
        self.assertTrue(blocked["overloaded"])
        self.assertFalse(blocked["valid_for_comparison"])

    def test_client_saturation_and_late_schedule(self):
        for result in [self.result(cpu_ns=1_900_000_000),self.result(late_ns=[20_000_000]*100)]:
            self.assertTrue(result["client_limited"])
            self.assertFalse(result["valid_for_comparison"])

    def test_partial_or_malformed_arrays_are_not_rankable(self):
        value=self.result(blocked_ns=[0]*99)
        self.assertFalse(value["complete"])
        self.assertIsNone(value["rps"])
        partial=self.result(latency_ns=[100_000]*90,errors=["transport closed"])
        self.assertFalse(partial["complete"])
        self.assertEqual(partial["observed_rps"],90)
        self.assertIsNone(partial["rps"])


if __name__=="__main__":
    unittest.main()
