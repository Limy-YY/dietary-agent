"""密码哈希单元测试（离线，不碰 DB）。"""
import unittest

from app.core.password import hash_password, verify_password


class PasswordTest(unittest.TestCase):
    def test_round_trip(self):
        stored = hash_password("Passw0rd123")
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertNotIn("Passw0rd123", stored)
        self.assertTrue(verify_password("Passw0rd123", stored))
        self.assertFalse(verify_password("wrong-password", stored))

    def test_salt_is_random(self):
        self.assertNotEqual(hash_password("same"), hash_password("same"))

    def test_none_and_garbage(self):
        self.assertFalse(verify_password("x", None))
        self.assertFalse(verify_password("x", ""))
        self.assertFalse(verify_password("x", "bcrypt$whatever"))
        self.assertFalse(verify_password("x", "scrypt$bad"))
        self.assertFalse(verify_password("x", "scrypt$16384$8$1$!!$!!"))


if __name__ == "__main__":
    unittest.main()
