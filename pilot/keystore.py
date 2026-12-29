"""Stores API keys in Windows Credential Manager, one for each service.

Claude's is deliberately not saved as ANTHROPIC_API_KEY: Claude Code reads that variable too, and would start
billing the API account.
"""
from __future__ import annotations

import pywintypes
import win32cred



def _target(service: str) -> str:
    return f"PC Pilot - {service or 'Claude'} API key"


def load_key(service: str = "") -> str | None:
    try:
        blob = win32cred.CredRead(_target(service), win32cred.CRED_TYPE_GENERIC)["CredentialBlob"]
    except pywintypes.error:
        return None
    return blob.decode("utf-16-le") or None


def save_key(key: str, service: str = "") -> None:
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC, "TargetName": _target(service), "UserName": "api-key",
        "CredentialBlob": key.strip(), "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    }, 0)


def delete_key(service: str = "") -> None:
    try:
        win32cred.CredDelete(_target(service), win32cred.CRED_TYPE_GENERIC, 0)
    except pywintypes.error:
        pass
