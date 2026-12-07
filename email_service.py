"""Reusable email service: owner notification + client acknowledgement."""
import logging, os, smtplib, ssl
from email.message import EmailMessage
from email.utils import formataddr
from html import escape

log = logging.getLogger("email")

class EmailError(Exception):
    pass

LABELS = [("name", "Client name"), ("company", "Company"), ("email", "Email"), ("phone", "Phone"),
          ("title", "Project title"), ("category", "Category"), ("description", "Description"),
          ("technologies", "Required technologies"), ("budget", "Estimated budget"),
          ("deadline", "Deadline"), ("extra", "Additional requirements")]

def _cfg():
    keys = ("EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "MY_RECEIVER_EMAIL")
    c = {k: os.getenv(k, "").strip() for k in keys}
    missing = [k for k, v in c.items() if not v]
    if missing:
        raise EmailError("Missing environment variables: " + ", ".join(missing))
    return c

def _line(s):  # block header injection
    return " ".join(str(s).split())

def _deliver(msg, c):
    port = int(c["EMAIL_PORT"])
    ctx = ssl.create_default_context()
    try:
        smtp = smtplib.SMTP_SSL(c["EMAIL_HOST"], port, timeout=20, context=ctx) if port == 465 \
            else smtplib.SMTP(c["EMAIL_HOST"], port, timeout=20)
        with smtp:
            if port != 465:
                smtp.starttls(context=ctx)
            smtp.login(c["EMAIL_HOST_USER"], c["EMAIL_HOST_PASSWORD"])
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError, ValueError) as e:
        raise EmailError(f"SMTP delivery failed: {e}") from e

def _base(c, to, subject):
    m = EmailMessage()
    m["From"] = formataddr((os.getenv("EMAIL_FROM_NAME", "Portfolio"), c["EMAIL_HOST_USER"]))
    m["To"], m["Subject"] = to, _line(subject)
    return m

def send_enquiry(d: dict) -> bool:
    """Send enquiry to the owner (raises EmailError on failure).
    Returns True if the client acknowledgement was also sent."""
    c = _cfg()
    rows = [(l, d.get(k) or "-") for k, l in LABELS]
    text = "\n".join(f"{l}: {v}" for l, v in rows)
    html = "<table cellpadding='6' style='font-family:sans-serif'>" + "".join(
        f"<tr><td><b>{escape(l)}</b></td><td style='white-space:pre-wrap'>{escape(str(v))}</td></tr>" for l, v in rows) + "</table>"
    m = _base(c, c["MY_RECEIVER_EMAIL"], f"New project enquiry: {d['title']} ({d['name']})")
    m["Reply-To"] = _line(d["email"])
    m.set_content("New project enquiry\n\n" + text)
    m.add_alternative(html, subtype="html")
    _deliver(m, c)

    try:
        a = _base(c, _line(d["email"]), f"Thanks, I received your enquiry: {d['title']}")
        a.set_content(f"Hi {d['name']},\n\nThanks for reaching out. I have received your project request "
                      f"and will reply by email soon.\n\nYour submission:\n\n{text}\n\nBest regards,\n"
                      f"{os.getenv('EMAIL_FROM_NAME', 'Shivanand Devakate')}")
        _deliver(a, c)
        return True
    except EmailError:
        log.exception("Acknowledgement email failed")
        return False
