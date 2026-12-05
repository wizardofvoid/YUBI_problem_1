import copy
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from bondengine.cache import ContractCache
from bondengine.calendar import validate_calendar
from bondengine.errors import BondError
from bondengine.parsing import parse_request
from bondengine.pricing import price
from bondengine.service import value
from tests.test_phase1 import SAMPLE
from tests.test_phase7 import curve_request


class Phase8CacheTests(unittest.TestCase):
    def test_shared_cache_publishes_one_entry_to_concurrent_callers(self):
        cache = ContractCache(1)
        barrier = Barrier(8)

        def read(_):
            barrier.wait()
            return value(SAMPLE, cache=cache)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(read, range(8)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual((cache.hits, cache.misses), (7, 1))

    def test_cached_and_uncached_results_are_identical(self):
        requests = [copy.deepcopy(SAMPLE), curve_request()]
        stub = copy.deepcopy(SAMPLE)
        stub["instrument"].update(issue_date="2026-03-01", accrual_start_date="2026-03-01")
        stub["settlement_date"] = "2026-03-01"
        requests.append(stub)
        cache = ContractCache(3)
        for request in requests:
            expected = json.dumps(value(request, cache=None), sort_keys=True, allow_nan=False)
            self.assertEqual(json.dumps(value(request, cache=cache), sort_keys=True,
                                        allow_nan=False), expected)
            self.assertEqual(json.dumps(value(request, cache=cache), sort_keys=True,
                                        allow_nan=False), expected)
        self.assertEqual((cache.hits, cache.misses, len(cache)), (3, 3, 3))

    def test_zero_coupon_frequency_is_part_of_key(self):
        request = curve_request()
        cache = ContractCache()
        first = value(request, cache=cache)
        request["compounding_frequency"] = 4
        second = value(request, cache=cache)
        self.assertEqual(second, value(request, cache=None))
        self.assertEqual(first, value(dict(request, compounding_frequency=2), cache=None))
        self.assertEqual(cache.misses, 2)

    def test_calendar_digest_is_part_of_key_even_when_version_is_same(self):
        request = copy.deepcopy(SAMPLE)
        request["instrument"].update(business_day_convention="MODIFIED_FOLLOWING",
                                     holiday_calendar_id="SAMPLE_IN")
        request["trace"] = True
        calendar_data = {"id": "SAMPLE_IN", "version": "same", "coverage_start": "2025-01-01",
                         "coverage_end": "2030-12-31", "weekend_days": [5, 6], "holidays": []}
        first = validate_calendar("SAMPLE_IN", calendar_data)
        calendar_data["holidays"] = ["2028-01-17"]
        second = validate_calendar("SAMPLE_IN", calendar_data)
        cache = ContractCache()
        parsed = parse_request(request)
        first_result = price(parsed, first, cache)
        second_result = price(parsed, second, cache)
        self.assertNotEqual(first.digest, second.digest)
        self.assertNotEqual(first_result["pricing_trace"], second_result["pricing_trace"])
        self.assertEqual(cache.misses, 2)

    def test_lru_eviction_and_failed_builds(self):
        cache = ContractCache(1)
        first = copy.deepcopy(SAMPLE)
        second = copy.deepcopy(SAMPLE)
        second["instrument"]["coupon_rate"] = .09
        value(first, cache=cache)
        value(second, cache=cache)
        value(first, cache=cache)
        self.assertEqual((cache.misses, len(cache)), (3, 1))
        invalid = copy.deepcopy(SAMPLE)
        invalid["instrument"]["first_coupon_date"] = "2026-06-15"
        for _ in range(2):
            with self.assertRaises(BondError):
                value(invalid, cache=cache)
        self.assertEqual((cache.misses, len(cache)), (3, 1))

    def test_signed_zero_does_not_reuse_a_different_coupon_trace(self):
        cache = ContractCache()
        request = copy.deepcopy(SAMPLE)
        request["trace"] = True
        for rate in (0.0, -0.0):
            request["instrument"]["coupon_rate"] = rate
            self.assertEqual(value(request, cache=cache), value(request, cache=None))
        self.assertEqual(cache.misses, 2)
