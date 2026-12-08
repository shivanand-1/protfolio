import logging, os, time
from collections import defaultdict, deque
from pathlib import Path
from typing import Optional
from email_service import EmailError, send_enquiry, send_review

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator
import re

from email_service import EmailError, send_enquiry
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")
CATEGORIES = {"AI/ML Application Development", "Generative AI and LLM Integration",
              "RAG-based Chatbot Development", "Python Backend Development",
              "Django and FastAPI Development", "Data Analysis and Machine Learning Solutions", "Other"}
EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")

def _clean(v: str) -> str:
    return "".join(ch for ch in v if ch.isprintable() or ch in "\n\t").strip()

class Enquiry(BaseModel):
    name: str
    company: str = ""
    email: str
    phone: str = ""
    title: str
    category: str
    description: str
    technologies: str = ""
    budget: str
    deadline: str
    extra: str = ""
    website: Optional[str] = ""   # honeypot: real users never fill this

    @field_validator("*", mode="before")
    @classmethod
    def strip(cls, v):
        return _clean(v) if isinstance(v, str) else ("" if v is None else v)

    @field_validator("name", "title", "budget", "deadline")
    @classmethod
    def required(cls, v, info):
        if not v: raise ValueError("This field is required.")
        if len(v) > {"name": 80, "title": 120}.get(info.field_name, 60): raise ValueError("Too long.")
        return v

    @field_validator("email")
    @classmethod
    def email_ok(cls, v):
        if not EMAIL_RE.match(v) or len(v) > 120: raise ValueError("Enter a valid email address.")
        return v

    @field_validator("category")
    @classmethod
    def cat_ok(cls, v):
        if v not in CATEGORIES: raise ValueError("Choose a valid category.")
        return v

    @field_validator("description")
    @classmethod
    def desc_ok(cls, v):
        if len(v) < 20: raise ValueError("Please describe the project in at least 20 characters.")
        if len(v) > 3000: raise ValueError("Description is too long (max 3000).")
        return v

    @field_validator("company", "phone", "technologies", "extra")
    @classmethod
    def optional_len(cls, v, info):
        if len(v) > {"company": 100, "phone": 30, "technologies": 300, "extra": 2000}[info.field_name]:
            raise ValueError("Too long.")
        return v
class Review(BaseModel):
    name: str
    email: str
    role: str = ""
    rating: int
    review: str
    website: Optional[str] = ""

    @field_validator("name", "email", "role", "review", mode="before")
    @classmethod
    def strip(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("name")
    @classmethod
    def name_ok(cls, v):
        if not v: raise ValueError("This field is required.")
        if len(v) > 80: raise ValueError("Too long.")
        return v

    @field_validator("email")
    @classmethod
    def email_ok(cls, v):
        if not EMAIL_RE.match(v) or len(v) > 120: raise ValueError("Enter a valid email address.")
        return v

    @field_validator("role")
    @classmethod
    def role_ok(cls, v):
        if len(v) > 100: raise ValueError("Too long.")
        return v

    @field_validator("rating")
    @classmethod
    def rating_ok(cls, v):
        if not 1 <= v <= 5: raise ValueError("Please choose a star rating.")
        return v

    @field_validator("review")
    @classmethod
    def review_ok(cls, v):
        if len(v) < 10: raise ValueError("Please write at least 10 characters.")
        if len(v) > 600: raise ValueError("Maximum 600 characters.")
        return v    

app = FastAPI(title="Freelancer Portfolio", docs_url=None, redoc_url=None)
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["POST"], allow_headers=["Content-Type"])

@app.middleware("http")
async def headers(request: Request, call_next):
    r = await call_next(request)
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                      "Referrer-Policy": "strict-origin-when-cross-origin"})
    return r

@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    errs = {}
    for e in exc.errors():
        loc = [p for p in e["loc"] if p != "body"]
        errs[str(loc[0]) if loc else "form"] = e["msg"].replace("Value error, ", "").replace("Field required", "This field is required.")
    return JSONResponse({"ok": False, "message": "Please fix the highlighted fields.", "errors": errs}, 422)

HITS = defaultdict(deque)
def limited(ip: str) -> bool:
    now, q = time.time(), HITS[ip]
    while q and now - q[0] > 3600: q.popleft()
    if len(q) >= int(os.getenv("RATE_LIMIT_PER_HOUR", "5")): return True
    q.append(now); return False

def client_ip(r: Request) -> str:
    if os.getenv("TRUST_PROXY") == "1" and r.headers.get("x-forwarded-for"):
        return r.headers["x-forwarded-for"].split(",")[0].strip()
    return r.client.host if r.client else "unknown"

@app.get("/api/health")
def health(): return {"ok": True}

@app.post("/api/enquiry")
async def enquiry(d: Enquiry, request: Request):
    ok_msg = "Thank you! Your project request has been sent. A confirmation email is on its way to you."

    if d.website:
        return {"ok": True, "message": ok_msg}

    if limited(client_ip(request)):
        return JSONResponse(
            {"ok": False, "message": "Too many requests. Please try again later."},
            429
        )

    try:
        acked = await run_in_threadpool(
            send_enquiry,
            d.model_dump(exclude={"website"})
        )

    except EmailError:
        log.exception("Enquiry email failed")
        return JSONResponse(
            {
                "ok": False,
                "message": "Sorry, your request could not be sent right now. Please try again later or email me directly."
            },
            502
        )

    return {
        "ok": True,
        "message": ok_msg if acked else
        "Thank you! Your project request has been sent to me. (The confirmation email could not be delivered.)"
    }


# Static frontend configuration
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

if not STATIC_DIR.exists():
    raise RuntimeError(f"Static directory not found: {STATIC_DIR}")
@app.post("/api/review")
async def review(d: Review, request: Request):
    ok_msg = "Thank you! Your review has been sent to me for approval."
    if d.website:
        return {"ok": True, "message": ok_msg}
    if limited("review:" + client_ip(request)):
        return JSONResponse({"ok": False, "message": "Too many requests. Please try again later."}, 429)
    try:
        await run_in_threadpool(send_review, d.model_dump(exclude={"website"}))
    except EmailError:
        log.exception("Review email failed")
        return JSONResponse({"ok": False, "message": "Sorry, your review could not be sent right now. Please try again later."}, 502)
    return {"ok": True, "message": ok_msg}
app.mount(
    "/",
    StaticFiles(directory=STATIC_DIR, html=True),
    name="site"
)
