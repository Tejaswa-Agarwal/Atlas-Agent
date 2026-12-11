"""Send account messages through an owner-configured authenticated TLS relay."""
import asyncio
from email.message import EmailMessage
import re
import smtplib
import ssl
from urllib.parse import urlencode

from app.core.team import row

ADDRESS = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"


class DeliveryError(Exception):
    pass


async def settings(state):
    return await row(state.db, "SELECT host,mode,sender,username,encrypted_password,public_origin FROM account_mail WHERE id=1")


def link(origin, kind, code):
    return f"{origin}/dashboard/#"+urlencode({kind:code})


def send(relay, password, recipient, title, content):
    host, mode, sender, user, _, _ = relay
    message = EmailMessage()
    message["From"],message["To"],message["Subject"] = sender,recipient,title
    message.set_content(content)
    tls = ssl.create_default_context()
    try:
        if mode == "tls":
            connection = smtplib.SMTP_SSL(host,465,timeout=8,context=tls)
        else:
            connection = smtplib.SMTP(host,587,timeout=8)
        with connection as smtp:
            smtp.set_debuglevel(0)
            if mode == "starttls":
                smtp.starttls(context=tls)
            smtp.login(user,password)
            smtp.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise DeliveryError("SMTP authentication failed. Check the relay login and app password.") from None
    except smtplib.SMTPRecipientsRefused:
        raise DeliveryError("The SMTP relay rejected the recipient.") from None
    except (ssl.SSLError,smtplib.SMTPNotSupportedError):
        raise DeliveryError("The SMTP relay could not establish verified TLS.") from None
    except (OSError,smtplib.SMTPException):
        raise DeliveryError("The SMTP relay was unavailable or rejected delivery.") from None


async def deliver(state, relay, recipient, title, content):
    if relay[0] not in state.settings.smtp_hosts:
        raise DeliveryError("The SMTP relay is outside the deployment allowlist.")
    if state.mail_slot.locked():
        raise DeliveryError("Email delivery is busy. Try again shortly.")
    async with state.mail_slot:
        secret=state.vault.decrypt(relay[4]).decode()
        task=asyncio.create_task(asyncio.to_thread(send,relay,secret,recipient,title,content))
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task,return_exceptions=True)
            raise


def normalize_address(value):
    if len(value)>254 or not re.fullmatch(ADDRESS,value):
        raise ValueError("Use one email address")
    return value.lower()


async def password_notice(state, uid):
    relay=await settings(state)
    recipient=await row(state.db,"SELECT email FROM account_emails WHERE user_id=?",(uid,))
    if relay and recipient:
        try:
            await deliver(state,relay,recipient[0],"Your Atlas password changed",
                          "Your Atlas account password was changed. Contact the installation owner if you did not make this change.")
        except DeliveryError:
            pass
