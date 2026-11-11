import unittest

from app.domain import DomainError, authenticate, authorize, machine_fixtures, preview_work_order


class DomainTests(unittest.TestCase):
    def test_unknown_identity_is_rejected(self):
        with self.assertRaises(DomainError) as caught:
            authenticate("forged-token")
        self.assertEqual(caught.exception.status, 401)

    def test_cross_tenant_read_is_rejected(self):
        with self.assertRaises(DomainError):
            authorize(authenticate("demo-engineer"), "plant-south")

    def test_security_role_is_read_only(self):
        with self.assertRaises(DomainError):
            authorize(authenticate("demo-security"), "plant-north", write=True)

    def test_engineer_can_approve(self):
        authorize(authenticate("demo-engineer"), "plant-north", write=True)

    def test_preview_has_no_machine_side_effect(self):
        machine = machine_fixtures()[0]
        original = dict(machine)
        preview = preview_work_order(machine, "Investigate spindle vibration")
        self.assertEqual(machine, original)
        self.assertEqual(preview["priority"], "high")
        self.assertIn("never operate", preview["side_effect"])

    def test_invalid_reason(self):
        for reason in ("short", " " * 20, "x" * 501):
            with self.assertRaises(DomainError):
                preview_work_order(machine_fixtures()[0], reason)

    def test_fixture_provenance(self):
        for machine in machine_fixtures():
            self.assertTrue(machine["source"].startswith("sandbox://"))
            self.assertIn("observed_at", machine)


if __name__ == "__main__":
    unittest.main()