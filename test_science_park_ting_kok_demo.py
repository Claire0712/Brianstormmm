import unittest

from science_park_ting_kok_demo import load_scenario


class ScienceParkTingKokDemoTest(unittest.TestCase):
    def test_loads_science_park_ting_kok_scenario(self):
        scenario = load_scenario("data/scenarios/science_park_ting_kok_scenario.json")

        self.assertEqual(scenario["task"]["start"], "hong_kong_science_park")
        self.assertEqual(scenario["task"]["destination"], "ting_kok_village")
        self.assertEqual(
            scenario["service_windows"][0]["days"],
            ["monday", "tuesday", "wednesday", "thursday", "friday"],
        )
        self.assertGreaterEqual(len(scenario["nodes"]), 6)

    def test_loads_rfz_geojson_as_no_fly_zones(self):
        from science_park_ting_kok_demo import load_rfz_zones

        zones = load_rfz_zones("data/geospatial/rfz.geojson")

        self.assertEqual(len(zones), 288)
        self.assertTrue(zones[0].zone_id)
        self.assertGreater(len(zones[0].polygon), 3)

    def test_runs_scenario_and_returns_route_result(self):
        from science_park_ting_kok_demo import run_scenario

        result = run_scenario(
            "data/scenarios/science_park_ting_kok_scenario.json",
            "data/geospatial/rfz.geojson",
        )

        self.assertIn(result["status"], {"direct", "charge_required"})
        self.assertEqual(result["path"][0]["node_id"], "hong_kong_science_park")
        self.assertEqual(result["path"][-1]["node_id"], "ting_kok_village")
        self.assertGreater(result["metrics"]["distance_km_estimate"], 0)
        self.assertEqual(result["rfz_summary"]["loaded_zone_count"], 288)
        self.assertGreater(len(result["data_limitations"]), 0)

    def test_writes_json_and_geojson_outputs(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from science_park_ting_kok_demo import run_scenario, write_outputs

        result = run_scenario(
            "data/scenarios/science_park_ting_kok_scenario.json",
            "data/geospatial/rfz.geojson",
        )

        with TemporaryDirectory() as directory:
            output_paths = write_outputs(result, directory)

            json_path = Path(output_paths["json"])
            geojson_path = Path(output_paths["geojson"])
            self.assertTrue(json_path.exists())
            self.assertTrue(geojson_path.exists())
            self.assertIn("route_result", json_path.name)
            self.assertIn("FeatureCollection", geojson_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
