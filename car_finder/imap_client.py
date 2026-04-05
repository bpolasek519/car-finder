from __future__ import annotations

import imaplib
from dataclasses import dataclass
from email.header import decode_header
from email.message import Message
from email.parser import BytesParser
from email.policy import default as default_policy
from typing import Iterable


@dataclass(frozen=True)
class ImapMessage:
    uid: int
    subject: str
    sender: str
    received_at: str
    raw_text: str


def _decode_header(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for content, encoding in parts:
        if isinstance(content, bytes):
            decoded.append(content.decode(encoding or "utf-8", errors="replace"))
        else:
            decoded.append(content)
    return "".join(decoded)


def _message_to_text(message: Message) -> str:
    if message.is_multipart():
        pieces = []
        for part in message.walk():
            content_type = part.get_content_type()
            if content_type in {"text/plain", "text/html"}:
                payload = part.get_payload(decode=True)
                if payload is None:
                    continue
                text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                pieces.append(text)
        return "\n".join(pieces)

    payload = message.get_payload(decode=True)
    if payload is None:
        return ""
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


def fetch_messages(
    host: str,
    port: int,
    username: str,
    password: str,
    label: str,
    last_uid: int,
) -> Iterable[ImapMessage]:
    with imaplib.IMAP4_SSL(host, port) as client:
        client.login(username, password)
        status, _ = client.select(label, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Failed to select label {label}")

        search_criteria = f"UID {last_uid + 1}:*"
        status, data = client.uid("search", None, search_criteria)
        if status != "OK":
            raise RuntimeError("IMAP search failed")

        uids = data[0].split()
        if not uids:
            return []

        parser = BytesParser(policy=default_policy)
        messages: list[ImapMessage] = []
        for raw_uid in uids:
            status, msg_data = client.uid("fetch", raw_uid, "(RFC822)")
            if status != "OK" or not msg_data:
                continue
            raw_bytes = msg_data[0][1]
            message = parser.parsebytes(raw_bytes)
            subject = _decode_header(message.get("Subject"))
            sender = _decode_header(message.get("From"))
            received_at = message.get("Date", "")
            raw_text = _message_to_text(message)
            messages.append(
                ImapMessage(
                    uid=int(raw_uid),
                    subject=subject,
                    sender=sender,
                    received_at=received_at,
                    raw_text=raw_text,
                )
            )
        return messages
