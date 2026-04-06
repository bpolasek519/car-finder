from __future__ import annotations

from email.message import EmailMessage
import smtplib


def send_email(
    *,
    smtp_host: str,
    smtp_port: int,
    username: str,
    password: str,
    to_addresses: tuple[str, ...],
    subject: str,
    text_body: str,
    html_body: str,
    from_address: str | None = None,
) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_address or username
    message["To"] = ", ".join(to_addresses)
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    with smtplib.SMTP_SSL(smtp_host, smtp_port) as smtp:
        smtp.login(username, password)
        smtp.send_message(message)
