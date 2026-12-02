# -*- coding: utf-8 -*-
"""
utils/secure.py —— 数据库加密与密码体系（V4.0.0）
------------------------------------------------------------------
设计要点
  1. 数据库用 SQLCipher 整库加密，密钥是一串随机的 32 字节 DEK（不直接用人输入的密码）。
  2. DEK 用「钥匙」包装后存到 data/vault.json：
       · 登录密码派生的 KEK 包装一份
       · 恢复码派生的 KEK 再包装一份（忘记登录密码时的后路）
     这样改登录密码只需要重新包装 DEK，不用重加密整个库。
  3. 二次密码（危险操作用）单独存哈希，和登录密码、恢复码三者互不相同。

vault.json 结构：
  {
    "version": 1,
    "iterations": 200000,
    "created_at": "...",
    "wraps": {
      "login":    {"salt": b64, "nonce": b64, "ct": b64},
      "recovery": {"salt": b64, "nonce": b64, "ct": b64}
    }
  }
"""
import base64
import datetime
import hashlib
import json
import os
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config

VAULT_NAME = "vault.json"
AAD = b"tice-vault-v1"
ITERATIONS = 200_000
RECOVERY_GROUPS = 6          # 恢复码 6 组
RECOVERY_GROUP_LEN = 4       # 每组 4 位


# ==================== 基础编解码 ====================
def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode((text or "").encode("ascii"))


def vault_path() -> str:
    return os.path.join(config.DATA_DIR, VAULT_NAME)


def vault_exists() -> bool:
    return os.path.isfile(vault_path())


def _read_vault() -> dict:
    with open(vault_path(), "r", encoding="utf-8") as fp:
        return json.load(fp)


def _write_vault(data: dict) -> None:
    config.ensure_dirs()
    tmp = vault_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, vault_path())


# ==================== 密钥派生 / 包装 ====================
def _derive(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"), salt,
                               iterations, dklen=32)


def _wrap(dek: bytes, password: str) -> dict:
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    key = _derive(password, salt, ITERATIONS)
    ct = AESGCM(key).encrypt(nonce, dek, AAD)
    return {"salt": _b64(salt), "nonce": _b64(nonce), "ct": _b64(ct)}


def _unwrap(wrap: dict, password: str, iterations: int):
    try:
        key = _derive(password, _unb64(wrap["salt"]), iterations)
        return AESGCM(key).decrypt(_unb64(wrap["nonce"]), _unb64(wrap["ct"]), AAD)
    except (InvalidTag, KeyError, ValueError):
        return None


# ==================== 恢复码 ====================
def _new_recovery_code() -> str:
    raw = base64.b32encode(secrets.token_bytes(15)).decode("ascii").rstrip("=")
    raw = raw[:RECOVERY_GROUPS * RECOVERY_GROUP_LEN]
    return "-".join(raw[i:i + RECOVERY_GROUP_LEN]
                    for i in range(0, len(raw), RECOVERY_GROUP_LEN))


def normalize_code(code: str) -> str:
    """去掉空格与横线，统一大写，便于容错输入。"""
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


# ==================== 对外接口 ====================
def create_vault(login_password: str):
    """
    首次创建：生成 DEK，用登录密码包装一份、用恢复码包装一份。
    返回 (dek_hex, recovery_code)。recovery_code 只在这里出现一次，务必让用户保存。
    """
    dek = secrets.token_bytes(32)
    code = _new_recovery_code()
    data = {
        "version": 1,
        "iterations": ITERATIONS,
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "wraps": {
            "login": _wrap(dek, login_password),
            "recovery": _wrap(dek, normalize_code(code)),
        },
    }
    _write_vault(data)
    return dek.hex(), code


def unlock(login_password: str):
    """用登录密码解出 DEK；密码错误返回 None。"""
    if not vault_exists():
        return None
    data = _read_vault()
    dek = _unwrap(data["wraps"]["login"], login_password, data.get("iterations", ITERATIONS))
    return dek.hex() if dek else None


def unlock_with_recovery(code: str):
    """用恢复码解出 DEK；错误返回 None。"""
    if not vault_exists():
        return None
    data = _read_vault()
    dek = _unwrap(data["wraps"]["recovery"], normalize_code(code),
                  data.get("iterations", ITERATIONS))
    return dek.hex() if dek else None


def change_login_password(dek_hex: str, new_password: str) -> None:
    """改登录密码：只是重新包装 DEK，不重加密数据库。"""
    data = _read_vault()
    data["wraps"]["login"] = _wrap(bytes.fromhex(dek_hex), new_password)
    data["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _write_vault(data)


def regenerate_recovery(dek_hex: str) -> str:
    """重新生成恢复码（旧码立即失效），返回新码。"""
    data = _read_vault()
    code = _new_recovery_code()
    data["wraps"]["recovery"] = _wrap(bytes.fromhex(dek_hex), normalize_code(code))
    data["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _write_vault(data)
    return code


def has_recovery() -> bool:
    if not vault_exists():
        return False
    try:
        return "recovery" in _read_vault().get("wraps", {})
    except Exception:
        return False


# ==================== 二次密码（与登录密码无关） ====================
OP_KEY = "op_password"


def hash_secret(raw: str) -> str:
    """生成 “salt$hash” 形式的可校验值（PBKDF2-HMAC-SHA256）。"""
    salt = secrets.token_bytes(16)
    digest = _derive(raw, salt, ITERATIONS)
    return "%s$%s" % (_b64(salt), _b64(digest))


def check_secret(raw: str, stored: str) -> bool:
    try:
        salt_b64, digest_b64 = (stored or "").split("$", 1)
        salt = _unb64(salt_b64)
        return secrets.compare_digest(_derive(raw, salt, ITERATIONS), _unb64(digest_b64))
    except Exception:
        return False
