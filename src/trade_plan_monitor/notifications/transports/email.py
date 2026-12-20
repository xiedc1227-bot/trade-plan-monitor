"""One encrypted SMTP delivery to exactly one previously verified mailbox."""

import asyncio
import smtplib
import ssl
from collections.abc import Callable
from contextlib import suppress
from email.message import EmailMessage
from html import escape
from threading import Event

from trade_plan_monitor.notifications.target_secrets import ResolvedDestination
from trade_plan_monitor.notifications.transports import ACCEPTED, REJECTED, TransportResult

_TIMEOUT = 5


class _Denied(Exception):
    """Carries a pre-DATA admission denial past the transport error mapping."""

    def __init__(self, error: Exception):
        super().__init__()
        self.error = error


def _compose(sender: str, recipient: str, text: str) -> EmailMessage:
    mail = EmailMessage()
    mail["From"] = sender
    mail["To"] = recipient
    mail["Subject"] = "模拟交易提醒 · " + " ".join(text.split())[:64]
    mail.set_content(text)
    mail.add_alternative(f"<pre>{escape(text)}</pre>", subtype="html")
    return mail


def _deliver(
    destination: ResolvedDestination,
    message: str,
    stopped: Event,
    admit: Callable[[], None] | None = None,
) -> TransportResult:
    fields = destination.credentials
    connection = None
    sending = False
    try:
        mail = _compose(fields["sender"], fields["recipient"], message)
        context = ssl.create_default_context()
        port = int(fields["port"])
        if stopped.is_set():
            raise asyncio.CancelledError
        if port == 465:
            connection = smtplib.SMTP_SSL(fields["host"], port, timeout=_TIMEOUT, context=context)
        else:
            connection = smtplib.SMTP(fields["host"], port, timeout=_TIMEOUT)
            connection.starttls(context=context)
        if stopped.is_set():
            raise asyncio.CancelledError
        connection.login(fields["username"], fields["password"])
        if stopped.is_set():
            raise asyncio.CancelledError
        if admit is not None:
            # The handshake and login may have outlived the send-start admission.
            # Nothing has been submitted yet, so a denial here is definitely unsent.
            try:
                admit()
            except Exception as error:
                raise _Denied(error) from None
            if stopped.is_set():
                raise asyncio.CancelledError
        sending = True
        refused = connection.send_message(
            mail, from_addr=fields["sender"], to_addrs=[fields["recipient"]]
        )
        if refused:
            return TransportResult("FAILED", "RECIPIENT_REJECTED")
        return ACCEPTED
    except _Denied as denied:
        raise denied.error from None
    except smtplib.SMTPAuthenticationError:
        return TransportResult("FAILED", "AUTH_FAILED")
    except smtplib.SMTPRecipientsRefused:
        return TransportResult("FAILED", "RECIPIENT_REJECTED")
    except smtplib.SMTPResponseException as error:
        if 400 <= error.smtp_code < 500:
            return TransportResult("RETRY_WAIT", "TEMPORARILY_UNAVAILABLE")
        return REJECTED
    except smtplib.SMTPNotSupportedError, ssl.SSLError:
        if sending:
            return TransportResult("UNKNOWN", "TRANSPORT_ERROR")
        return TransportResult("FAILED", "TRANSPORT_ERROR")
    except TimeoutError:
        if sending:
            return TransportResult("UNKNOWN", "TIMEOUT")
        return TransportResult("RETRY_WAIT", "CONNECT_FAILED")
    except Exception:
        if sending:
            return TransportResult("UNKNOWN", "TRANSPORT_ERROR")
        return TransportResult("RETRY_WAIT", "CONNECT_FAILED")
    finally:
        if connection is not None:
            # Closing after DATA must never change a confirmed result or cause a second send.
            with suppress(OSError):
                connection.close()


async def send(
    destination: ResolvedDestination,
    message: str,
    *,
    admit: Callable[[], None] | None = None,
) -> TransportResult:
    # Cancelling to_thread does not stop a running login. Fence DATA after
    # cancellation so a late login cannot deliver a message after shutdown.
    # ``admit`` runs after login, before DATA. Its exception is re-raised unchanged.
    stopped = Event()
    try:
        return await asyncio.to_thread(_deliver, destination, message, stopped, admit)
    finally:
        stopped.set()
