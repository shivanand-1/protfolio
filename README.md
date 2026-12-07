# Freelancer Portfolio (FastAPI + static site)

Your original single-file portfolio is now `static/index.html` (same design, converted to a freelancer site).
`app/` is a small FastAPI backend that receives project enquiries and emails them to you.

```
freelancer-portfolio/
├─ app/main.py            API: POST /api/enquiry, validation, rate limit, serves the site
├─ app/email_service.py   SMTP email service (owner mail + client acknowledgement)
├─ static/index.html      The website (edit the CONFIG/SERVICES blocks in the <script>)
├─ requirements.txt  .env.example  .gitignore
```

## Install
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then fill in your values
```

## SMTP setup
- **Gmail**: turn on 2-Step Verification, create an *App Password* (Google Account > Security > App passwords).
  Use `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_HOST_USER=<your gmail>`, `EMAIL_HOST_PASSWORD=<app password>`.
- Port 587 uses STARTTLS, port 465 uses SSL. Other providers (Brevo, Zoho, Mailgun SMTP) work the same way.
- `MY_RECEIVER_EMAIL` is where enquiries arrive. Replies go straight to the client (Reply-To is set).
- Never commit `.env`. Credentials live only on the server.

## Run and test locally
```bash
uvicorn app.main:app --reload        # open http://127.0.0.1:8000
```
1. Click **Hire Me**, submit an invalid form: you should see field errors.
2. Submit a valid enquiry: you get a success message, the enquiry lands in `MY_RECEIVER_EMAIL`, and the client address gets an acknowledgement (use a second email of yours to check).
3. Wrong SMTP password: the form shows a friendly error and the server log shows the reason.
4. Submit more than `RATE_LIMIT_PER_HOUR` times: you get "Too many requests".

## Deploy
Open `static/index.html` through the FastAPI server (same domain), so no CORS setup is needed.
- **Render / Railway**: connect the repo, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, add the env vars in the dashboard, set `TRUST_PROXY=1`.
- **VPS**: run uvicorn under systemd behind Nginx with HTTPS (Let's Encrypt), set `TRUST_PROXY=1`.
- Static hosting (Netlify etc.) for the HTML only: deploy the API separately, set `apiUrl` in `CONFIG` to its full URL and `ALLOWED_ORIGINS` to your site URL.
- Rate limiting is in-memory (per process). If you run several workers, use a shared store such as Redis.

## Customise
- `CONFIG` in `static/index.html`: email, LinkedIn, GitHub, `resume` (put `resume.pdf` in `static/` and set `"resume.pdf"`), `photo`, `availability` (`open:false` shows "Currently unavailable").
- `TESTIMONIALS`: leave empty until you have genuine ones; the section stays hidden.
- Project links: add `repo` and `demo` to each entry in `PROJECTS`.

## Security notes
Server-side validation and length limits, honeypot field, per-IP rate limiting, header-injection protection, HTML-escaped email body, credentials only in environment variables, security headers. The API takes JSON with no cookies or sessions, so classic CSRF does not apply.
