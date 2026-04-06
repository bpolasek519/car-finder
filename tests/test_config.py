from pathlib import Path
import tempfile
import textwrap
import unittest

from car_finder.config import load_config


class ConfigTests(unittest.TestCase):
    def test_email_recipients_list_is_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.toml"
            path.write_text(
                textwrap.dedent(
                    """
                    [email]
                    enabled = true
                    recipients = ["one@example.com", "two@example.com"]
                    """
                ).strip(),
                encoding="utf-8",
            )

            config = load_config(path)

            self.assertEqual(
                config.email.recipients,
                ("one@example.com", "two@example.com"),
            )

    def test_legacy_single_recipient_still_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.toml"
            path.write_text(
                textwrap.dedent(
                    """
                    [email]
                    enabled = true
                    recipient = "one@example.com"
                    """
                ).strip(),
                encoding="utf-8",
            )

            config = load_config(path)

            self.assertEqual(config.email.recipients, ("one@example.com",))


if __name__ == "__main__":
    unittest.main()
