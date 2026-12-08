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
    keys = ("EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD", "MY_RECEIVER_EMAIL", "BREVO_API_KEY")
    c = {k: os.getenv(k, "").strip() for k in keys}
    # With BREVO_API_KEY set, mail is sent over HTTPS and the SMTP settings are not needed.
    need = ["MY_RECEIVER_EMAIL"] + ([] if c["BREVO_API_KEY"] else list(keys[:4]))
    missing = [k for k in need if not c[k]]
    if missing:
        raise EmailError("Missing environment variables: " + ", ".join(missing))
    return c

def _line(s):  # block header injection
    return " ".join(str(s).split())

def _brevo(msg, c):
    """Send over HTTPS (port 443), which works on hosts that block SMTP ports."""
    import json, urllib.error, urllib.request
    from email.utils import parseaddr
    p = {"sender": {"name": os.getenv("EMAIL_FROM_NAME", "Portfolio"),
                    "email": os.getenv("BREVO_SENDER_EMAIL", "").strip() or c["MY_RECEIVER_EMAIL"]},
         "to": [{"email": parseaddr(str(msg["To"]))[1]}], "subject": str(msg["Subject"])}
    if msg["Reply-To"]:
        p["replyTo"] = {"email": parseaddr(str(msg["Reply-To"]))[1]}
    t, h = msg.get_body(("plain",)), msg.get_body(("html",))
    if t: p["textContent"] = t.get_content()
    if h: p["htmlContent"] = h.get_content()
    req = urllib.request.Request(
        url="https://api.brevo.com/v3/smtp/email",
        data=json.dumps(p).encode(),
        headers={"api-key": c["BREVO_API_KEY"],
                 "Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": "portfolio-mailer/1.0"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=20).close()
    except urllib.error.HTTPError as e:
        raise EmailError(f"Brevo API error {e.code}: {e.read()[:300]!r}") from e
    except OSError as e:
        raise EmailError(f"Brevo API request failed: {e}") from e

def _deliver(msg, c):
    if c["BREVO_API_KEY"]:
        return _brevo(msg, c)
    ctx = ssl.create_default_context()
    try:
        port = int(c["EMAIL_PORT"])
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
    sender = c["EMAIL_HOST_USER"] or os.getenv("BREVO_SENDER_EMAIL", "").strip() or c["MY_RECEIVER_EMAIL"]
    m["From"] = formataddr((os.getenv("EMAIL_FROM_NAME", "Portfolio"), sender))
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


def send_review(d: dict) -> None:
    """Email a submitted review to the owner for approval (nothing is published automatically)."""
    c = _cfg()
    stars = "★" * int(d["rating"]) + "☆" * (5 - int(d["rating"]))
    m = _base(c, c["MY_RECEIVER_EMAIL"], f"New customer review: {d['rating']}/5 from {d['name']}")
    m["Reply-To"] = _line(d["email"])
    body = (f"Rating: {stars} ({d['rating']}/5)\nName: {d['name']}\nEmail: {d['email']}\n"
            f"Company/role: {d.get('role') or '-'}\n\nReview:\n{d['review']}\n\n"
            "To publish it after verifying the client, add this to REVIEWS in static/index.html:\n"
            f'[{d["rating"]},{d["review"]!r},{d["name"]!r},{(d.get("role") or "")!r}],')
    m.set_content(body)
    _deliver(m, c)