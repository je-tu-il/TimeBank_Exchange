import unittest
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

import server
from auth_engine import AuthEngine

class TestTimeBank(unittest.TestCase):
    def setUp(self):
        self.test_db = os.path.join(BASE_DIR, "test_accounts.db")
        if os.path.exists(self.test_db):
            os.remove(self.test_db)
        self.auth = AuthEngine(self.test_db)

    def tearDown(self):
        if os.path.exists(self.test_db):
            os.remove(self.test_db)

    def test_wallet_init(self):
        self.assertIn("user_id", server.WALLET)
        self.assertGreater(server.WALLET["balance_minutes"], 0)

    def test_user_auth_and_wallet_payload(self):
        # 1. Register mobile user
        ok, res = self.auth.register("screen@control.app", "ZenDigital2026", "Jules")
        self.assertTrue(ok)
        self.assertIn("token", res)
        self.assertEqual(res["user"]["email"], "screen@control.app")

        # 2. Verify token payload
        ok_v, payload = self.auth.verify_token(res["token"])
        self.assertTrue(ok_v)
        self.assertEqual(payload["email"], "screen@control.app")

if __name__ == "__main__":
    unittest.main()
