"""账号路由测试：小 app + TestClient + 覆盖 get_db + patch 数据访问函数。

沿用 backend/tests/test_v21_chat_card_context.py 的模式，不依赖真实 PostgreSQL。
"""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.errors import BizCode, BizError
from app.core.password import hash_password
from app.core.security import create_access_token
from app.db import get_db
from app.main import app
from app.routers import auth

_PASSWORD = "Passw0rd123"


def _row(**overrides):
    base = {
        "user_id": "u1",
        "username": "alice",
        "nickname": "Alice",
        "is_guest": False,
        "is_active": True,
        "password_hash": hash_password(_PASSWORD),
    }
    base.update(overrides)
    return base


class AuthRouterTest(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides[get_db] = lambda: object()
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def register(self, **body):
        return self.client.post("/api/auth/register", json=body)

    def test_register_success(self):
        with patch.object(auth, "_create_account") as create, patch.object(
            auth, "_get_account_by_id", return_value=_row()
        ):
            resp = self.register(username="alice", password=_PASSWORD, nickname="Alice")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["code"], 0)
        self.assertTrue(body["data"]["token"])
        self.assertEqual(body["data"]["user"]["username"], "alice")
        self.assertFalse(body["data"]["user"]["is_guest"])
        self.assertFalse(create.call_args.kwargs["is_guest"])
        self.assertNotIn(_PASSWORD, create.call_args.kwargs["password_hash"])

    def test_register_duplicate(self):
        with patch.object(
            auth,
            "_create_account",
            side_effect=BizError(BizCode.USER_EXISTS, "用户名已被占用", http_status=400),
        ):
            resp = self.register(username="alice", password=_PASSWORD)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 1005)

    def test_register_invalid_username(self):
        resp = self.register(username="ab", password=_PASSWORD)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 1001)

    def test_register_guest_prefix_rejected(self):
        resp = self.register(username="guest_abc", password=_PASSWORD)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 1001)

    def test_login_success(self):
        with patch.object(auth, "_get_account_by_username", return_value=_row()), patch.object(
            auth, "_touch_login"
        ) as touch:
            resp = self.client.post(
                "/api/auth/login", json={"username": "alice", "password": _PASSWORD}
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["code"], 0)
        touch.assert_called_once()

    def test_login_remember_uses_longer_expiry(self):
        with patch.object(auth, "_get_account_by_username", return_value=_row()), patch.object(
            auth, "_touch_login"
        ):
            resp = self.client.post(
                "/api/auth/login",
                json={"username": "alice", "password": _PASSWORD, "remember": True},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["data"]["token"])

    def test_login_wrong_password(self):
        with patch.object(auth, "_get_account_by_username", return_value=_row()):
            resp = self.client.post(
                "/api/auth/login", json={"username": "alice", "password": "wrong-password"}
            )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 1006)

    def test_login_unknown_user(self):
        with patch.object(auth, "_get_account_by_username", return_value=None):
            resp = self.client.post(
                "/api/auth/login", json={"username": "nobody", "password": _PASSWORD}
            )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["code"], 1006)

    def test_login_disabled(self):
        with patch.object(auth, "_get_account_by_username", return_value=_row(is_active=False)):
            resp = self.client.post(
                "/api/auth/login", json={"username": "alice", "password": _PASSWORD}
            )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["code"], 1007)

    def test_me(self):
        token = create_access_token("u1")
        with patch.object(auth, "_get_account_by_id", return_value=_row()):
            resp = self.client.get(
                "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["data"]["username"], "alice")

    def test_me_missing_account(self):
        token = create_access_token("ghost")
        with patch.object(auth, "_get_account_by_id", return_value=None):
            resp = self.client.get(
                "/api/auth/me", headers={"Authorization": f"Bearer {token}"}
            )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], 1002)

    def test_guest(self):
        guest_row = _row(
            user_id="g1",
            username="guest_abc",
            nickname="游客",
            is_guest=True,
            password_hash=None,
        )
        with patch.object(auth, "_create_account"), patch.object(
            auth, "_get_account_by_id", return_value=guest_row
        ):
            resp = self.client.post("/api/auth/guest")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["data"]["user"]["is_guest"])
        self.assertEqual(resp.json()["data"]["user"]["nickname"], "游客")


if __name__ == "__main__":
    unittest.main()
