"""
Automated test of the complete donation workflow (no browser needed).

Run from the project folder:
    python -m unittest tests.test_backend -v
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

# Use a temporary database so the real one is never touched.
TEMP_DIR = tempfile.mkdtemp()
os.environ["FOODWASTE_DB"] = os.path.join(TEMP_DIR, "test.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth  # noqa: E402
import food_management as fm  # noqa: E402
from database import get_connection, init_db  # noqa: E402


def future(hours=5):
    return datetime.now() + timedelta(hours=hours)


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        auth.ensure_default_users()

    def login(self, email, password):
        user, _ = auth.login_user(email, password)
        self.assertIsNotNone(user, "login failed for " + email)
        return user

    def test_01_database_and_default_accounts(self):
        conn = get_connection()
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
        self.assertIn("users", tables)
        self.assertIn("food_donations", tables)
        self.assertEqual(self.login(auth.ADMIN_EMAIL, auth.ADMIN_PASSWORD)["role"], "admin")

    def test_02_password_is_hashed(self):
        conn = get_connection()
        stored = conn.execute("SELECT password_hash FROM users WHERE email = ?", (auth.ADMIN_EMAIL,)).fetchone()[0]
        conn.close()
        self.assertNotIn(auth.ADMIN_PASSWORD, stored)
        self.assertTrue(auth.verify_password(auth.ADMIN_PASSWORD, stored))
        self.assertFalse(auth.verify_password("wrong", stored))

    def test_03_registration_validation(self):
        ok, _ = auth.register_user("Test Donor", "td@example.com", "secret1", "secret1", "donor", "9876543210")
        self.assertTrue(ok)
        self.assertFalse(auth.register_user("Test Donor", "td@example.com", "secret1", "secret1", "donor", "9876543210")[0])
        self.assertFalse(auth.register_user("X", "x@example.com", "secret1", "secret1", "donor", "9876543210")[0])
        self.assertFalse(auth.register_user("Name", "bad-email", "secret1", "secret1", "donor", "9876543210")[0])
        self.assertFalse(auth.register_user("Name", "n@example.com", "123", "123", "donor", "9876543210")[0])
        self.assertFalse(auth.register_user("Name", "n@example.com", "secret1", "other1", "donor", "9876543210")[0])
        self.assertFalse(auth.register_user("Name", "n@example.com", "secret1", "secret1", "donor", "12345")[0])
        self.assertFalse(auth.register_user("Name", "n@example.com", "secret1", "secret1", "admin", "9876543210")[0])

    def test_04_login_failures(self):
        self.assertIsNone(auth.login_user("nobody@example.com", "x")[0])
        self.assertIsNone(auth.login_user(auth.ADMIN_EMAIL, "wrong")[0])
        self.assertIsNone(auth.login_user("", "")[0])

    def test_05_full_workflow(self):
        donor = self.login(auth.DEMO_DONOR_EMAIL, auth.DEMO_DONOR_PASSWORD)
        receiver = self.login(auth.DEMO_RECEIVER_EMAIL, auth.DEMO_RECEIVER_PASSWORD)
        other_receiver = auth.register_user("Other NGO", "other@example.com", "secret1", "secret1", "receiver", "9123456780")
        self.assertTrue(other_receiver[0])
        other = self.login("other@example.com", "secret1")

        # Donor adds food
        ok, msg = fm.add_donation(donor["id"], "Veg Biryani", "Fresh", "Cooked Meals", "5 kg", 20, "Main Road", future())
        self.assertTrue(ok, msg)
        mine = fm.get_donor_donations(donor["id"])
        food_id = mine[0]["id"]
        self.assertEqual(mine[0]["status"], "Available")

        # Receiver sees it; search and filter work
        self.assertTrue(any(i["id"] == food_id for i in fm.get_available_donations()))
        self.assertTrue(any(i["id"] == food_id for i in fm.get_available_donations("biryani", "Cooked Meals")))
        self.assertFalse(any(i["id"] == food_id for i in fm.get_available_donations("pizza")))
        self.assertFalse(any(i["id"] == food_id for i in fm.get_available_donations("", "Beverages")))

        # Donor cannot claim; receiver can; second receiver cannot
        self.assertFalse(fm.claim_donation(food_id, donor["id"])[0])
        self.assertTrue(fm.claim_donation(food_id, receiver["id"])[0])
        self.assertFalse(fm.claim_donation(food_id, other["id"])[0])
        self.assertFalse(any(i["id"] == food_id for i in fm.get_available_donations()))

        # Donor sees Claimed and cannot delete it
        self.assertEqual(fm.get_donor_donations(donor["id"])[0]["status"], "Claimed")
        self.assertFalse(fm.delete_donation(food_id, donor["id"])[0])

        # Only the claiming receiver can complete
        self.assertFalse(fm.complete_donation(food_id, other["id"])[0])
        self.assertFalse(fm.complete_donation(food_id, donor["id"])[0])
        self.assertTrue(fm.complete_donation(food_id, receiver["id"])[0])
        self.assertEqual(fm.get_donor_donations(donor["id"])[0]["status"], "Completed")
        self.assertFalse(fm.complete_donation(food_id, receiver["id"])[0])

        stats = fm.get_receiver_stats(receiver["id"])
        self.assertEqual(stats["completed"], 1)

    def test_06_delete_rules(self):
        donor = self.login(auth.DEMO_DONOR_EMAIL, auth.DEMO_DONOR_PASSWORD)
        other_donor = self.login("td@example.com", "secret1")
        fm.add_donation(donor["id"], "Bread", "", "Bakery Items", "10 loaves", 10, "Shop 4", future())
        food_id = fm.get_donor_donations(donor["id"])[0]["id"]
        self.assertFalse(fm.delete_donation(food_id, other_donor["id"])[0])   # not the owner
        self.assertTrue(fm.delete_donation(food_id, donor["id"])[0])          # owner, unclaimed
        self.assertFalse(fm.delete_donation(food_id, donor["id"])[0])         # already gone

    def test_07_donation_validation(self):
        donor = self.login(auth.DEMO_DONOR_EMAIL, auth.DEMO_DONOR_PASSWORD)
        receiver = self.login(auth.DEMO_RECEIVER_EMAIL, auth.DEMO_RECEIVER_PASSWORD)
        good = dict(donor_id=donor["id"], title="Rice", description="", category="Cooked Meals",
                    quantity="2 kg", servings=5, location="Hotel", deadline=future())
        self.assertTrue(fm.add_donation(**{**good, "title": "Rice"})[0])
        self.assertFalse(fm.add_donation(**{**good, "title": "  "})[0])
        self.assertFalse(fm.add_donation(**{**good, "category": "Weapons"})[0])
        self.assertFalse(fm.add_donation(**{**good, "quantity": ""})[0])
        self.assertFalse(fm.add_donation(**{**good, "servings": 0})[0])
        self.assertFalse(fm.add_donation(**{**good, "servings": "abc"})[0])
        self.assertFalse(fm.add_donation(**{**good, "location": ""})[0])
        self.assertFalse(fm.add_donation(**{**good, "deadline": datetime.now() - timedelta(hours=1)})[0])
        self.assertFalse(fm.add_donation(**{**good, "donor_id": receiver["id"]})[0])  # receiver cannot donate

    def test_08_expired_food_not_claimable(self):
        donor = self.login(auth.DEMO_DONOR_EMAIL, auth.DEMO_DONOR_PASSWORD)
        receiver = self.login(auth.DEMO_RECEIVER_EMAIL, auth.DEMO_RECEIVER_PASSWORD)
        fm.add_donation(donor["id"], "Soup", "", "Cooked Meals", "3 L", 6, "Cafe", future(1))
        food_id = fm.get_donor_donations(donor["id"])[0]["id"]
        past = (datetime.now() - timedelta(hours=2)).strftime(fm.DATETIME_FORMAT)
        conn = get_connection()
        with conn:
            conn.execute("UPDATE food_donations SET pickup_deadline = ? WHERE id = ?", (past, food_id))
        conn.close()
        self.assertFalse(any(i["id"] == food_id for i in fm.get_available_donations()))
        self.assertFalse(fm.claim_donation(food_id, receiver["id"])[0])

    def test_09_admin_functions(self):
        admin = self.login(auth.ADMIN_EMAIL, auth.ADMIN_PASSWORD)
        donor = self.login(auth.DEMO_DONOR_EMAIL, auth.DEMO_DONOR_PASSWORD)
        stats = fm.get_stats()
        self.assertGreaterEqual(stats["users"], 3)
        self.assertEqual(stats["donations"], stats["available"] + stats["claimed"] + stats["completed"])
        users = fm.get_all_users(admin["id"])
        self.assertTrue(users and "password_hash" not in users[0])
        self.assertEqual(fm.get_all_users(donor["id"]), [])         # non-admin gets nothing
        self.assertEqual(fm.get_all_donations(donor["id"]), [])
        listings = fm.get_all_donations(admin["id"])
        self.assertTrue(listings)
        self.assertFalse(fm.admin_delete_donation(listings[0]["id"], donor["id"])[0])
        self.assertTrue(fm.admin_delete_donation(listings[0]["id"], admin["id"])[0])
        self.assertFalse(fm.admin_delete_donation(listings[0]["id"], admin["id"])[0])


if __name__ == "__main__":
    unittest.main()
