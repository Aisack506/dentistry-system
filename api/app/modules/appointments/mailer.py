import asyncio
import html
from typing import cast
import resend
from app.core.config import settings
from app.core.exceptions import ServiceError


def _send_resend_email_sync(payload: resend.Emails.SendParams) -> None:
    resend.api_key = settings.RESEND_API_KEY
    resend.Emails.send(payload)


async def send_email_reminder(
    *,
    to_email: str,
    patient_name: str,
    appointment_id: int,
    scheduled_start_at_str: str,
    specialty_or_doctor: str | None = None,
) -> None:
    safe_name = html.escape(patient_name)
    safe_schedule = html.escape(scheduled_start_at_str)
    safe_details = html.escape(specialty_or_doctor) if specialty_or_doctor else None

    details_html = (
        f"<p><strong>Especialidad / Profesional:</strong> {safe_details}</p>"
        if safe_details
        else ""
    )

    payload = cast(
        resend.Emails.SendParams,
        cast(
            object,
            {
                "from": settings.MAIL_FROM,
                "to": [to_email],
                "subject": f"Recordatorio de cita #{appointment_id}",
                "html": (
                    f"<p>Hola <strong>{safe_name}</strong>,</p>"
                    f"<p>Te recordamos que tienes una cita programada para el "
                    f"<strong>{safe_schedule}</strong>.</p>"
                    f"{details_html}"
                ),
            },
        ),
    )

    try:
        await asyncio.to_thread(_send_resend_email_sync, payload)
    except Exception as exc:
        raise ServiceError(
            status_code=502,
            detail="Failed to dispatch email reminder via Resend",
        ) from exc