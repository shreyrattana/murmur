"""Stores the API key in Windows Credential Manager.

It is deliberately not saved as ANTHROPIC_API_KEY: Claude Code reads that variable too, and would start
billing the API account.
"""
from __future__ import annotations

import pywintypes
import win32cred

TARGET = "PC Pilot - Claude API key"


def load_key() -> str | None:
    try:
        blob = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"]
    except pywintypes.error:
        return None
    return blob.decode("utf-16-le") or None


def save_key(key: str) -> None:
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC, "TargetName": TARGET, "UserName": "api-key",
        "CredentialBlob": key.strip(), "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    }, 0)


def delete_key() -> None:
    try:
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC, 0)
    except pywintypes.error:
        pass
