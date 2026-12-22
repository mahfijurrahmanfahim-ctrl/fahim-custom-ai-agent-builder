import unittest

from agent_team import AGENT_STAGES, AgentTeamError, run_agent_team
from pipeline import check_html
from safe_web import validate_public_url


class AgentTeamPartialResultTests(unittest.TestCase):
    def test_completed_steps_survive_later_failure(self):
        calls = []
        completed = []

        def fake_model(messages):
            calls.append(messages)
            if len(calls) == 3:
                raise RuntimeError("simulated provider outage")
            return f"completed output {len(calls)}"

        def on_step(step):
            completed.append(step)

        with self.assertRaises(AgentTeamError) as raised:
            run_agent_team(
                {
                    "business_name": "Example Cafe",
                    "website": "https://example.com",
                    "evidence": "Test evidence only",
                },
                fake_model,
                on_step=on_step,
            )

        self.assertEqual(raised.exception.failed_agent, AGENT_STAGES[2]["name"])
        self.assertEqual(len(raised.exception.completed), 2)
        self.assertEqual(len(completed), 2)


class PublicUrlValidationTests(unittest.TestCase):
    def test_rejects_local_and_private_ip_addresses(self):
        for url in (
            "http://127.0.0.1",
            "http://10.0.0.5",
            "http://192.168.1.10",
            "http://[::1]",
            "http://localhost",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_public_url(url)

    def test_rejects_unsupported_schemes_ports_and_credentials(self):
        for url in (
            "file:///etc/passwd",
            "https://example.com:8443",
            "https://user:pass@example.com",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_public_url(url)

    def test_accepts_public_ip_address(self):
        parsed = validate_public_url("https://1.1.1.1/")
        self.assertEqual(parsed.scheme, "https")


class WebsiteSignalScoreTests(unittest.TestCase):
    def test_score_exposes_each_component_and_is_bounded(self):
        score, findings, components = check_html(
            '<html><head><meta name="viewport" content="width=device-width">'
            '<meta name="description" content="Cafe"></head>'
            '<body><a href="https://instagram.com/example">Instagram</a>'
            '<a href="mailto:hello@example.com">Contact</a> menu</body></html>'
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertIn("social_link_missing", components)
        self.assertNotIn("No mobile viewport tag found", findings)


if __name__ == "__main__":
    unittest.main()
