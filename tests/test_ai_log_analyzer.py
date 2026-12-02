import unittest
from scripts.ai_log_analyzer import analyze_logs, normalize_line


class TestAILogAnalyzer(unittest.TestCase):
    def test_normalize_line_masks_dynamic_tokens(self):
        raw = '2026-12-02T10:15:30Z 10.244.0.12 "GET /health HTTP/1.1" 200 latency=14ms'
        normalized = normalize_line(raw)
        self.assertIn("<TIMESTAMP>", normalized)
        self.assertIn("<IP>", normalized)
        self.assertIn("<LATENCY>", normalized)

    def test_healthy_logs_score_high(self):
        logs = [
            '10.244.0.5 - - [02/Dec/2026:10:00:00 +0000] "GET /health HTTP/1.1" 200 64 latency=12ms',
            '10.244.0.5 - - [02/Dec/2026:10:00:05 +0000] "GET /metrics HTTP/1.1" 200 1024 latency=15ms',
        ] * 5
        report = analyze_logs(logs)
        self.assertEqual(report["status"], "HEALTHY")
        self.assertEqual(report["health_score"], 100)
        self.assertEqual(len(report["fault_matches"]), 0)

    def test_detects_db_outage_and_latency_spike(self):
        logs = [
            f'10.244.0.5 "GET /api/notes HTTP/1.1" 200 latency={12 + i}ms' for i in range(10)
        ] + [
            '10.244.0.5 "POST /api/notes HTTP/1.1" 500 latency=950ms',
            'psycopg2.OperationalError: could not connect to server: Connection refused',
            'Traceback (most recent call last): KeyError in notes handler',
        ]
        report = analyze_logs(logs)
        self.assertEqual(report["status"], "CRITICAL")
        self.assertLess(report["health_score"], 60)
        names = {hit["name"] for hit in report["fault_matches"]}
        self.assertIn("Database Connectivity Failure", names)
        self.assertIn("Application Runtime Exception", names)
        self.assertGreaterEqual(len(report["latency_anomalies"]), 1)


if __name__ == "__main__":
    unittest.main()
