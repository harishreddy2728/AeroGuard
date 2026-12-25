"""Configurable SMTP email notification service for AeroGuard AI."""

from __future__ import annotations

import logging
import os
import re
import smtplib
from email.message import EmailMessage
from typing import Any

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EmailNotificationService:
    """Send recovery notifications via configurable SMTP credentials in environment variables."""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        sender: str | None = None,
        use_tls: bool | None = None,
    ) -> None:
        load_dotenv()
        self.host = (host if host is not None else os.getenv("SMTP_HOST", "")).strip()
        port_raw = str(port if port is not None else os.getenv("SMTP_PORT", "587")).strip()
        try:
            self.port = int(port_raw)
        except ValueError:
            self.port = 587
        self.username = (username if username is not None else os.getenv("SMTP_USER", "")).strip()
        self.password = password if password is not None else os.getenv("SMTP_PASSWORD", "")
        self.sender = (
            sender if sender is not None else os.getenv("SMTP_SENDER", "") or self.username
        ).strip()
        tls_env = os.getenv("SMTP_USE_TLS", "true").strip().lower()
        self.use_tls = use_tls if use_tls is not None else tls_env in ("1", "true", "yes")

    def is_configured(self) -> bool:
        """Return True when required SMTP host and credentials are configured."""
        return bool(self.host and self.username and self.password and self.sender)

    @staticmethod
    def validate_recipient(email: str) -> bool:
        """Return True if recipient looks like a valid email address."""
        return bool(email and EMAIL_REGEX.match(email.strip()))

    def send_email(
        self,
        recipient: str,
        subject: str,
        body_text: str,
    ) -> dict[str, Any]:
        """Send an email over SMTP, failing safely if unconfigured or invalid."""
        to_addr = str(recipient or "").strip()
        if not self.validate_recipient(to_addr):
            return {
                "sent": False,
                "configured": self.is_configured(),
                "error": f"Invalid recipient email address: '{recipient}'.",
            }

        if not self.is_configured():
            return {
                "sent": False,
                "configured": False,
                "error": "SMTP credentials are not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, and SMTP_SENDER in .env.",
                "preview": {"to": to_addr, "subject": subject, "body": body_text},
            }

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.sender
        msg["To"] = to_addr
        msg.set_content(body_text)

        try:
            if self.port == 465:
                with smtplib.SMTP_SSL(self.host, self.port, timeout=15) as server:
                    server.login(self.username, self.password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(self.host, self.port, timeout=15) as server:
                    if self.use_tls:
                        server.starttls()
                    server.login(self.username, self.password)
                    server.send_message(msg)
            logger.info("Sent AeroGuard notification email '%s' to %s", subject, to_addr)
            return {"sent": True, "configured": True, "recipient": to_addr, "subject": subject}
        except Exception as exc:
            logger.warning("SMTP send failed: %s", type(exc).__name__)
            return {
                "sent": False,
                "configured": True,
                "error": f"Failed to send email: {exc}",
            }

    def send_recovery_recommendation(
        self,
        recipient: str,
        case_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Notify passenger of top recovery recommendation and search-result disclaimer."""
        rec = case_data.get("Recommended") or {}
        case_id = case_data.get("Case ID", "N/A")
        fare = rec.get("price_inr")
        fare_str = f"INR {fare:,.0f}" if isinstance(fare, (int, float)) else "Unavailable"

        subject = f"AeroGuard AI Recovery Recommendation — {case_id}"
        body = (
            f"Hello {case_data.get('Passenger', 'Passenger')},\n\n"
            f"Here is your top flight recovery recommendation for {case_data.get('Departure')} -> "
            f"{case_data.get('Destination')} on {case_data.get('Date')}:\n\n"
            f"- Flight: {rec.get('airline', 'Airline')} {rec.get('flight_code', 'N/A')}\n"
            f"- Route / Schedule: {rec.get('route', 'N/A')}\n"
            f"- Duration: {rec.get('duration_label', 'N/A')} | Stops: {rec.get('stops', 0)}\n"
            f"- Search Fare: {fare_str} (search result only; not a confirmed fare)\n"
            f"- AI Ranking Score: {rec.get('score', 'N/A')}/100\n"
            f"- Validation Status: {rec.get('validation_status', 'REVIEW REQUIRED')}\n\n"
            "IMPORTANT: This is an AI recommendation requiring your explicit approval. "
            "No airline reservation or ticket has been booked.\n"
        )
        return self.send_email(recipient, subject, body)

    def send_approval_status(
        self,
        recipient: str,
        approval_record: dict[str, Any],
    ) -> dict[str, Any]:
        """Notify passenger that their approval choice was recorded locally (not booked)."""
        case_id = approval_record.get("case_id", "N/A")
        subject = f"AeroGuard AI Approval Recorded — {case_id} (Not Booked)"
        fare = approval_record.get("search_fare")
        fare_str = f"INR {fare:,.0f}" if isinstance(fare, (int, float)) else "Unavailable"
        body = (
            f"Your passenger approval has been recorded for recovery case {case_id}.\n\n"
            f"- Selected Flight: {approval_record.get('selected_airline', '')} "
            f"{approval_record.get('selected_flight_number', '')}\n"
            f"- Search Fare at Approval: {fare_str}\n"
            f"- Approval Status: {approval_record.get('approval_status', 'approved')}\n"
            f"- Approved At (UTC): {approval_record.get('approved_at', '')}\n"
            f"- Booking Authorized: {bool(approval_record.get('booking_authorized', False))}\n\n"
            "IMPORTANT: Recording approval does NOT issue an airline ticket or confirm live seat inventory. "
            "Please complete booking directly with the airline or an authorized travel provider.\n"
        )
        return self.send_email(recipient, subject, body)

    def send_booking_status(
        self,
        recipient: str,
        booking_record: dict[str, Any],
    ) -> dict[str, Any]:
        """Send booking status ONLY when genuinely confirmed with a carrier PNR."""
        if not (booking_record.get("booking_confirmed") is True and booking_record.get("pnr_confirmed")):
            return {
                "sent": False,
                "configured": self.is_configured(),
                "error": "Refused to send booking confirmation: booking is not genuinely confirmed.",
            }

        case_id = booking_record.get("case_id", "N/A")
        subject = f"AeroGuard AI Confirmed Booking Status — {case_id}"
        body = (
            f"Booking confirmed for recovery case {case_id}.\n\n"
            f"- Flight: {booking_record.get('flight_number', 'N/A')}\n"
            f"- Confirmed PNR: {booking_record['pnr_confirmed']}\n"
        )
        return self.send_email(recipient, subject, body)

    def send_recovery_update(
        self,
        recipient: str,
        case_id: str,
        update_title: str,
        update_details: str,
    ) -> dict[str, Any]:
        """Send an important recovery update email."""
        subject = f"AeroGuard AI Update ({case_id}): {update_title}"
        body = (
            f"Recovery Case: {case_id}\n"
            f"Update: {update_title}\n\n"
            f"{update_details}\n"
        )
        return self.send_email(recipient, subject, body)
