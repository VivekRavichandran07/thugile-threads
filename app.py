import base64
import sqlite3
import json
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import ssl
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
from urllib.parse import quote, unquote, urljoin, urlparse
from datetime import datetime, timedelta, timezone
import time
from xml.sax.saxutils import escape as xml_escape
import requests
from flask import Flask, Response, abort, g, render_template, request, redirect, url_for, flash, jsonify, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_connection, init_db, now_iso
from image_assets import product_image_alt, webp_image_url
from shipping import shipping_charge, delivery_window, postal_region


def load_env_file(path):
    try:
        with open(path, encoding="utf-8") as env_file:
            lines = env_file.readlines()
    except FileNotFoundError:
        return

    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[7:].lstrip()
        key, separator, value = entry.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        os.environ.setdefault(key, value)


load_env_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
railway_environment = os.environ.get("RAILWAY_ENVIRONMENT")
secret_key = os.environ.get("SECRET_KEY")
if railway_environment and not secret_key:
    raise RuntimeError("Set a strong SECRET_KEY in the Railway service variables.")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "fallback-dev-secret-key")
secure_cookie_setting = os.environ.get("SESSION_COOKIE_SECURE")
if secure_cookie_setting is None:
    secure_cookie = bool(railway_environment)
elif secure_cookie_setting.strip().lower() in {"1", "true", "yes", "on"}:
    secure_cookie = True
elif secure_cookie_setting.strip().lower() in {"0", "false", "no", "off"}:
    secure_cookie = False
else:
    raise RuntimeError("SESSION_COOKIE_SECURE must be a boolean value.")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=secure_cookie,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    SESSION_REFRESH_EACH_REQUEST=False,
    PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL", "https://thugilethreads.store").rstrip("/"),
)
app.config["UPLOAD_FOLDER"] = os.environ.get(
    "UPLOAD_FOLDER",
    os.path.join(app.static_folder, "uploads"),
)
app.config["ALLOWED_EXTENSIONS"] = {"png", "jpg", "jpeg", "webp"}
DEFAULT_GOOGLE_CLIENT_ID = "296701170942-b4p3gv5us65uape6unq1jtqhsbljdutf.apps.googleusercontent.com"
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
init_db()


def synchronize_admin_accounts():
    admin_emails = sorted(
        {
            email.strip().lower()
            for email in os.environ.get("ADMIN_EMAILS", "").split(",")
            if email.strip()
        }
    )
    conn = get_connection()
    try:
        if admin_emails:
            placeholders = ",".join("?" for _ in admin_emails)
            matched_count = conn.execute(
                f"SELECT COUNT(*) FROM users WHERE lower(email) IN ({placeholders})",
                admin_emails,
            ).fetchone()[0]
            conn.execute(
                f"UPDATE users SET is_admin = CASE WHEN lower(email) IN ({placeholders}) "
                "THEN 1 ELSE 0 END",
                admin_emails,
            )
            if matched_count != len(admin_emails):
                app.logger.warning(
                    "Some ADMIN_EMAILS values do not match a registered account; "
                    "register those accounts before granting admin access."
                )
        else:
            conn.execute("UPDATE users SET is_admin = 0")
        conn.commit()
    finally:
        conn.close()


synchronize_admin_accounts()


@app.before_request
def require_admin_access():
    if request.endpoint == "admin_login":
        return None
    if not (
        request.path == "/admin"
        or request.path.startswith("/admin/")
        or request.path == "/api/newsletter/subscribers"
    ):
        return None

    user_id = session.get("user_id")
    conn = get_connection()
    try:
        user = (
            conn.execute("SELECT is_admin FROM users WHERE id = ?", (user_id,)).fetchone()
            if user_id is not None
            else None
        )
    finally:
        conn.close()

    if user is not None and user["is_admin"]:
        return None

    if request.path == "/api/newsletter/subscribers":
        status_code = 401 if user_id is None else 403
        return jsonify({"error": "Administrator access required."}), status_code

    abort(403)


RATE_LIMITS = {
    "auth_login": (10, 15 * 60),
    "auth_check_user": (20, 15 * 60),
    "auth_register": (5, 60 * 60),
    "forgot_password": (5, 60 * 60),
    "send_contact_message": (5, 60 * 60),
    "subscribe_newsletter": (5, 60 * 60),
    "request_restock": (5, 60 * 60),
    "suggest_product_name": (5, 60 * 60),
}


def csrf_token():
    token = session.get("_csrf_token")
    if not isinstance(token, str) or len(token) < 32:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def enforce_rate_limit(endpoint):
    limit, window_seconds = RATE_LIMITS[endpoint]
    now = int(time.time())
    window_start = now - now % window_seconds
    client_address = request.remote_addr or "unknown"
    client_key = hashlib.sha256(
        f"{app.config['SECRET_KEY']}:{client_address}".encode("utf-8")
    ).hexdigest()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO request_rate_limits (route_key, client_key, window_start, request_count)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(route_key, client_key) DO UPDATE SET
                request_count = CASE
                    WHEN request_rate_limits.window_start = excluded.window_start
                    THEN request_rate_limits.request_count + 1
                    ELSE 1
                END,
                window_start = excluded.window_start
            """,
            (endpoint, client_key, window_start),
        )
        count = conn.execute(
            "SELECT request_count FROM request_rate_limits WHERE route_key = ? AND client_key = ?",
            (endpoint, client_key),
        ).fetchone()["request_count"]
        conn.execute(
            "DELETE FROM request_rate_limits WHERE window_start < ?",
            (now - 24 * 60 * 60,),
        )
        conn.commit()
    finally:
        conn.close()
    if count > limit:
        return jsonify({"error": "Too many requests. Please try again later."}), 429, {
            "Retry-After": str(window_seconds - (now - window_start))
        }
    return None


@app.before_request
def protect_mutating_requests():
    if request.endpoint == "cashfree_payment_webhook":
        return None  # Cashfree authenticates this server-to-server request with a signature.
    csrf_token()
    if request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        supplied_token = (
            request.headers.get("X-CSRFToken")
            or request.form.get("csrf_token")
            or ""
        )
        if not hmac.compare_digest(supplied_token, session["_csrf_token"]):
            return jsonify({"error": "Request verification failed. Reload the page and try again."}), 400
    if request.endpoint in RATE_LIMITS:
        return enforce_rate_limit(request.endpoint)
    return None


app.config["CSP_MODE"] = os.getenv("CSP_MODE", "report-only").strip().lower()
if app.config["CSP_MODE"] not in {"legacy", "report-only", "enforce"}:
    raise RuntimeError("CSP_MODE must be legacy, report-only, or enforce.")


@app.template_global()
def csp_nonce():
    if "csp_nonce" not in g:
        g.csp_nonce = secrets.token_urlsafe(24)
    return g.csp_nonce


@app.after_request
def add_security_headers(response):
    policy = "; ".join([
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "form-action 'self' https://api.cashfree.com",
        "script-src 'self' 'unsafe-inline' https://accounts.google.com https://sdk.cashfree.com",
        "style-src 'self' 'unsafe-inline' https://accounts.google.com",
        "font-src 'self'",
        "img-src 'self' data: https:",
        "connect-src 'self' https://accounts.google.com https://*.cashfree.com",
        "frame-src https://accounts.google.com https://*.cashfree.com",
    ])
    mode = app.config["CSP_MODE"]
    if mode == "legacy":
        response.headers.setdefault("Content-Security-Policy", policy)
    else:
        stricter_policy = policy.replace(
            "script-src 'self' 'unsafe-inline'",
            f"script-src 'self' 'nonce-{csp_nonce()}'",
            1,
        )
        if mode == "enforce":
            response.headers.setdefault("Content-Security-Policy", stricter_policy)
        else:
            response.headers.setdefault("Content-Security-Policy", policy)
            response.headers.setdefault("Content-Security-Policy-Report-Only", stricter_policy)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path == "/shop/reset-password":
        response.headers["Referrer-Policy"] = "no-referrer"
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if app.config["SESSION_COOKIE_SECURE"]:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    response.headers["X-CSRF-Token"] = csrf_token()

    if response.mimetype == "text/html":
        html = response.get_data(as_text=True)
        token = escape(session["_csrf_token"], quote=True)
        csrf_meta = f'<meta name="csrf-token" content="{token}">'
        if re.search(r'<meta\s+name=["\']csrf-token["\']', html, re.I):
            html = re.sub(
                r'<meta\s+name=["\']csrf-token["\'][^>]*>',
                csrf_meta,
                html,
                count=1,
                flags=re.I,
            )
        else:
            html = re.sub(r"</head>", f"  {csrf_meta}\n</head>", html, count=1, flags=re.I)
        html = re.sub(
            r"<form\b([^>]*)>",
            lambda match: match.group(0) + (
                f'<input type="hidden" name="csrf_token" value="{token}">'
                if re.search(r"\bmethod\s*=\s*['\"]?post\b", match.group(1), re.I)
                and not re.search(r'name=["\']csrf_token["\']', match.group(0), re.I)
                else ""
            ),
            html,
            flags=re.I,
        )
        response.set_data(html)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers.add("Vary", "Cookie")
    return response


@app.context_processor
def csrf_template_context():
    return {"csrf_token": csrf_token}


def establish_user_session(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    session["user_email"] = user["email"]
    session["user_phone"] = user["phone"] if user["phone"] else None
    session["user_address"] = user["address"] if user["address"] else None
    session["user_city"] = user["city"] if user["city"] else None
    session["user_pincode"] = user["pincode"] if user["pincode"] else None


def send_storefront_email(email_message, timeout=15):
    smtp_username = os.environ.get("SMTP_USERNAME", "").strip()
    smtp_password = os.environ.get("SMTP_PASSWORD", "")
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    try:
        smtp_port = int(os.environ.get("SMTP_PORT", "465"))
    except ValueError as error:
        raise ValueError("SMTP_PORT must be a valid port number.") from error
    if (
        not smtp_username
        or not smtp_password
        or not smtp_host
        or smtp_port not in {465, 587}
    ):
        raise ValueError("SMTP credentials and port 465 or 587 must be configured.")

    email_message["From"] = formataddr(("Thugile & Threads", smtp_username))
    if smtp_port == 465:
        smtp_connection = smtplib.SMTP_SSL(
            smtp_host,
            smtp_port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
    else:
        smtp_connection = smtplib.SMTP(smtp_host, smtp_port, timeout=timeout)
    accepted = False
    try:
        with smtp_connection as smtp:
            if smtp_port == 587:
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            smtp.login(smtp_username, smtp_password)
            smtp.send_message(email_message)
            accepted = True
    except OSError:
        if not accepted:
            raise
        # A failed QUIT does not undo the server's acceptance of the message.
        app.logger.warning("SMTP connection did not close cleanly after accepting a message.")


def page_metadata(path):
    pages = {
        "/": (
            "Thugile & Threads | Chudidar & Indian Occasionwear",
            "Discover thoughtfully made chudidars and Indian occasionwear from Thugile & Threads.",
        ),
        "/shop/": (
            "Thugile & Threads | Chudidar & Indian Occasionwear",
            "Discover thoughtfully made chudidars and Indian occasionwear from Thugile & Threads.",
        ),
        "/shop/collections": (
            "Shop Chudidar Collections | Thugile & Threads",
            "Explore handcrafted chudidar sets, cotton co-ords, and occasionwear from Thugile & Threads.",
        ),
        "/shop/contact": (
            "Contact Thugile & Threads | Customer Care",
            "Contact Thugile & Threads about orders, sizing, collections, or anything else. We would love to help.",
        ),
        "/shop/checkout": (
            "Secure Checkout | Thugile & Threads",
            "Review your order and complete your Thugile & Threads purchase securely.",
        ),
        "/shop/payment/cashfree/return": (
            "Payment Status | Thugile & Threads",
            "View the status of your Thugile & Threads payment.",
        ),
        "/shop/our-story": (
            "Our Story | Thugile & Threads",
            "Learn about the story, craft, and inspiration behind Thugile & Threads.",
        ),
        "/shop/shipping": (
            "My Account, Orders & Shipping | Thugile & Threads",
            "Manage your Thugile & Threads account, saved addresses, and order history.",
        ),
        "/shop/shipping-returns": (
            "Shipping & Returns | Thugile & Threads",
            "Read Thugile & Threads shipping, delivery, and return information before placing an order.",
        ),
        "/shop/terms": (
            "Terms & Conditions | Thugile & Threads",
            "Read the terms and conditions for using the Thugile & Threads website and store.",
        ),
        "/shop/privacy-policy": (
            "Privacy Policy | Thugile & Threads",
            "Learn how Thugile & Threads handles account, order, and contact information.",
        ),
        "/shop/reset-password": (
            "Reset Your Password | Thugile & Threads",
            "Securely reset your Thugile & Threads account password using your private reset link.",
        ),
    }
    return pages.get(path)


def product_item_list_json_ld():
    base_url = app.config["PUBLIC_BASE_URL"]
    page_url = urljoin(base_url + "/", "shop/collections")
    collection = request.args.get("category") if request.endpoint == "collections" else None
    products = sorted(
        (item for item in catalog_for_collection(collection) if item["in_stock"]),
        key=lambda item: (item["name"], item["color"] or "", item["id"]),
    )
    items = []
    for index, product in enumerate(products, start=1):
        image = product["image_url"] or ""
        product_url = urljoin(base_url + "/", product["url"].lstrip("/"))
        structured_product = {
            "@type": "Product",
            "name": product["name"],
            "description": (
                f"{product['color']} {product['category'] or 'Indian wear'} from Thugile & Threads."
                if product["color"]
                else f"{product['category'] or 'Indian wear'} from Thugile & Threads."
            ),
            "url": product_url,
            "offers": {
                "@type": "Offer",
                "priceCurrency": "INR",
                "price": f"{product['discounted_price'] or product['price']:.2f}",
                "availability": "https://schema.org/InStock",
                "url": product_url,
            },
        }
        if image:
            structured_product["image"] = [urljoin(base_url + "/", image.lstrip("/"))]
        items.append({
            "@type": "ListItem",
            "position": index,
            "item": structured_product,
        })
    return json.dumps(
        {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": items},
        ensure_ascii=True,
        separators=(",", ":"),
    ).replace("<", "\\u003c")


@app.after_request
def version_storefront_script(response):
    if response.mimetype == "text/html" and not response.direct_passthrough:
        html = response.get_data(as_text=True)
        for filename in ("script.js", "style.css", "checkout.js", "shipping.js", "reset-password.js"):
            asset_path = os.path.join(app.static_folder, "storefront", filename)
            with open(asset_path, "rb") as asset_file:
                version = hashlib.sha256(asset_file.read()).hexdigest()[:12]
            html = re.sub(
                r"(/static/storefront/" + re.escape(filename) + r")(?:\?[^\"']*)?(?=[\"'])",
                lambda match: match.group(1) + "?v=" + version,
                html,
            )
        response.set_data(html)
    return response


@app.after_request
def add_storefront_seo(response):
    seo_path = "/" if request.path in {"/", "/shop/"} else request.path.rstrip("/")
    metadata = page_metadata("/shop/" if request.path == "/shop/" else seo_path)
    override = g.get("seo_override")
    if override and response.status_code == 200:
        metadata = (override["title"], override["description"])
    if metadata is None or response.mimetype != "text/html":
        return response
    title, description = metadata
    base_url = app.config["PUBLIC_BASE_URL"]
    canonical_path = "/" if request.path in {"/", "/shop/"} else seo_path
    canonical_url = urljoin(base_url + "/", canonical_path.lstrip("/"))
    image_url = (override or {}).get("image") or urljoin(base_url + "/", "static/storefront/assets/thugile-and-threads-logo.webp")
    og_type = (override or {}).get("type", "website")
    html = response.get_data(as_text=True)
    html = re.sub(
        r"<title\b[^>]*>.*?</title>",
        f"<title>{escape(title)}</title>",
        html,
        count=1,
        flags=re.I | re.S,
    )
    html = re.sub(
        r'<meta\s+name=["\']description["\'][^>]*>',
        "",
        html,
        flags=re.I,
    )
    html = re.sub(r'<link\s+rel=["\']canonical["\'][^>]*>', "", html, flags=re.I)
    seo_tags = (
        f'<meta name="description" content="{escape(description, quote=True)}">'
        f'<link rel="canonical" href="{escape(canonical_url, quote=True)}">'
        f'<meta property="og:type" content="{og_type}">'
        f'<meta property="og:title" content="{escape(title, quote=True)}">'
        f'<meta property="og:description" content="{escape(description, quote=True)}">'
        f'<meta property="og:url" content="{escape(canonical_url, quote=True)}">'
        f'<meta property="og:image" content="{escape(image_url, quote=True)}">'
        f'<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{escape(title, quote=True)}">'
        f'<meta name="twitter:description" content="{escape(description, quote=True)}">'
        f'<meta name="twitter:image" content="{escape(image_url, quote=True)}">'
    )
    for env_name, tag_name in (
        ("GOOGLE_SITE_VERIFICATION", "google-site-verification"),
        ("BING_SITE_VERIFICATION", "msvalidate.01"),
    ):
        verification = os.environ.get(env_name, "").strip()
        if verification:
            seo_tags += f'<meta name="{tag_name}" content="{escape(verification, quote=True)}">'
    if request.path in {"/", "/shop/"}:
        site_identity = json.dumps({
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "Thugile & Threads",
            "alternateName": ["Thugile Threads", "thugilethreads.store"],
            "url": base_url + "/",
        }, ensure_ascii=True).replace("<", "\\u003c")
        seo_tags += f'<script type="application/ld+json">{site_identity}</script>'
    if request.path in {
        "/shop/checkout",
        "/shop/shipping",
        "/shop/reset-password",
        "/shop/payment/cashfree/return",
    }:
        seo_tags += '<meta name="robots" content="noindex, nofollow">'
    html = re.sub(r"</head>", f"  {seo_tags}\n</head>", html, count=1, flags=re.I)
    if request.path in {"/", "/shop/", "/shop/collections"}:
        html = re.sub(
            r"</body>",
            f'<script type="application/ld+json">{product_item_list_json_ld()}</script></body>',
            html,
            count=1,
            flags=re.I,
        )
    response.set_data(html)
    return response


def get_google_client_id():
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip() or DEFAULT_GOOGLE_CLIENT_ID


@app.context_processor
def google_auth_template_context():
    return {"google_client_id": get_google_client_id()}


def inject_google_client_id(page):
    client_id = escape(get_google_client_id(), quote=True)
    return re.sub(
        r'(data-client_id\s*=\s*)(["\'])(.*?)\2',
        lambda match: f'{match.group(1)}"{client_id}"',
        page,
        count=1,
        flags=re.IGNORECASE,
    )


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


def parse_date(iso_str):
    return datetime.fromisoformat(iso_str)


def parse_product_prices(form):
    selling_price = float(form["selling_price"])
    discounted_price = float(form.get("discounted_price") or selling_price)
    if discounted_price < 0 or discounted_price > selling_price:
        raise ValueError("Discounted price must be between ₹0 and the selling price.")
    return selling_price, discounted_price


app.add_template_global(product_image_alt)


def product_image_variants(name, image_url):
    assets_dir = os.path.join(app.static_folder, "storefront", "assets", "Chudidar")
    gallery_stem = {
        "aavaarampoo": "MaragathaManjal",
        "cherry blossom": "CherryBlossom",
        "maragatha manjal": "MaragathaManjal",
        "naaval": "Naaval",
        "purple elixir": "PurpleElixir",
        "ponmayil": "Ponmayil",
        "regal bloom": "RegalBloom",
        "rani varnam": "RaniVarnam",
        "pista aura - scallop": "PistaAuraScallop",
        "rose wine": "RoseWine",
        "mango mist": "MangoMist",
        "pistachio bloom": "PistachioBloom",
        "lotus charm": "LotusCharm",
        "lavender haze": "LavenderHaze",
    }.get((name or "").strip().casefold())
    if gallery_stem:
        gallery = [
            f"{gallery_stem}{number}.webp" for number in range(1, 6)
            if os.path.isfile(os.path.join(assets_dir, f"{gallery_stem}{number}.webp"))
        ]
        if gallery:
            return [f"/static/storefront/assets/Chudidar/{filename}" for filename in gallery]
    original_gallery = {"twilightlilac": "TwilightLilac", "sundownolive": "SundownOlive", "indigoarrows": "IndigoArrows", "pistaroyale": "PistaRoyale", "pistaaura": "PistaAura", "orchidmist": "OrchidMist", "purplepeacock": "PurplePeacock", "thalir": "Thalir", "royalteal": "RoyalTeal", "citruscharm": "CitrusCharm", "kungumam": "Kungumam", "karmughil": "Karmughil"}.get(
        re.sub(r"[^a-z0-9]", "", (name or "").lower())
    )
    if original_gallery:
        return [
            f"/static/storefront/assets/Chudidar/{original_gallery}{number}.webp"
            for number in range(1, 6)
        ]
    image_path = unquote((image_url or "").split("?", 1)[0])
    raw_image_stem = os.path.splitext(os.path.basename(image_path))[0].lower()
    if "_" in raw_image_stem:
        raw_image_stem = raw_image_stem.split("_", 1)[-1]
    image_stem = re.sub(r"[^a-z0-9]", "", raw_image_stem)
    normalized_name = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    variants = []
    filenames = os.listdir(assets_dir) if os.path.isdir(assets_dir) else []
    for filename in filenames:
        stem, extension = os.path.splitext(filename)
        if ":" in filename or extension.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        if extension.lower() != ".webp" and os.path.isfile(os.path.join(assets_dir, stem + ".webp")):
            continue
        normalized_stem = re.sub(r"[^a-z0-9]", "", stem.lower())
        matches_image = image_stem and (
            normalized_stem == image_stem
            or re.fullmatch(rf"{re.escape(image_stem)}\d+", normalized_stem)
        )
        matches_name = not image_stem and (
            normalized_stem == normalized_name
            or normalized_stem.startswith(normalized_name)
        )
        if matches_image or matches_name:
            variants.append("/static/storefront/assets/Chudidar/" + filename)
    if not variants and image_url:
        variants.append(webp_image_url(image_url))
    return sorted(
        variants,
        key=lambda path: (
            1 if re.search(r"-\d+\.[a-z0-9]+$", path, re.I) else 0,
            path.lower(),
        ),
    )


# ---------------------------------------------------------------
# STOREFRONT
# ---------------------------------------------------------------
@app.route("/")
@app.route("/shop/")
def shop():
    """Serve the public boutique from the same app as the inventory system."""
    html_path = os.path.join(app.static_folder, "storefront", "index.html")
    with open(html_path, "r") as f:
        page = f.read()
    return inject_google_client_id(page)


@app.route("/googled9f82b121fbf0657.html")
def google_search_verification_file():
    response = send_from_directory(
        os.path.join(app.static_folder, "search-verification"),
        "googled9f82b121fbf0657.html",
    )
    response.direct_passthrough = False
    return response


@app.route("/BingSiteAuth.xml")
def bing_search_verification_file():
    return send_from_directory(
        os.path.join(app.static_folder, "search-verification"),
        "BingSiteAuth.xml",
        mimetype="application/xml",
    )


@app.route("/robots.txt")
def robots_txt():
    sitemap_url = urljoin(app.config["PUBLIC_BASE_URL"] + "/", "sitemap.xml")
    return Response(
        "User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /api/\n"
        "Disallow: /shop/checkout\nDisallow: /shop/shipping\n"
        "Disallow: /shop/reset-password\nDisallow: /shop/payment/\n"
        f"Sitemap: {sitemap_url}\n",
        mimetype="text/plain",
    )


@app.get("/.well-known/assetlinks.json")
def android_asset_links():
    fingerprints = [
        value.strip().upper()
        for value in os.environ.get("ANDROID_APP_SIGNING_SHA256", "").split(",")
        if value.strip()
    ]
    if not fingerprints or any(
        not re.fullmatch(r"(?:[0-9A-F]{2}:){31}[0-9A-F]{2}", value)
        for value in fingerprints
    ):
        abort(404)
    return jsonify([{
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": "store.thugilethreads.app",
            "sha256_cert_fingerprints": fingerprints,
        },
    }])


@app.route("/sitemap.xml")
def sitemap_xml():
    base_url = app.config["PUBLIC_BASE_URL"]
    paths = (
        "/", "/shop/collections", "/shop/contact", "/shop/our-story",
        "/shop/shipping-returns", "/shop/terms", "/shop/privacy-policy",
    ) + tuple(item["url"] for item in store_catalog())
    locations = "".join(
        f"<url><loc>{xml_escape(urljoin(base_url + '/', path.lstrip('/')))}</loc></url>"
        for path in paths
    )
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{locations}</urlset>",
        mimetype="application/xml",
    )


CONTACT_TOPICS = {
    "Order or delivery": (),
    "Product and sizing": ("Product details", "Size and fit", "Availability"),
    "Returns and exchanges": ("Return", "Exchange", "Refund status"),
    "Something else": (),
}


@app.route("/shop/contact")
@app.route("/shop/contact/")
def contact_page():
    return render_template("contact.html", topics=CONTACT_TOPICS if session.get("user_id") else None)


@app.route("/api/store/restock", methods=["POST"])
def request_restock():
    user_id = session.get("user_id")
    if user_id is None:
        return jsonify({"error": "Please log in to request availability updates."}), 401
    data = request.get_json(silent=True)
    product_id = data.get("product_id") if isinstance(data, dict) else None
    if type(product_id) is not int:
        return jsonify({"error": "Choose a valid product."}), 400
    conn = get_connection()
    try:
        user = conn.execute("SELECT name, email, phone FROM users WHERE id = ?", (user_id,)).fetchone()
        product = conn.execute("SELECT * FROM products WHERE id = ? AND is_archived = 0", (product_id,)).fetchone()
        if user is None:
            return jsonify({"error": "Please log in again."}), 401
        if product is None:
            return jsonify({"error": "Product not found."}), 404
        available = conn.execute(
            "SELECT 1 FROM products WHERE name = ? AND COALESCE(color, '') = ? AND is_archived = 0 AND quantity > 0",
            (product["name"], product["color"] or ""),
        ).fetchone()
        if available:
            return jsonify({"error": "This product is available now. Please refresh the catalog."}), 409
    finally:
        conn.close()
    message = EmailMessage()
    message["To"] = os.environ.get("CONTACT_EMAIL", "thugile.official@gmail.com").strip()
    message["Reply-To"] = user["email"]
    message["Subject"] = "Thugile product availability request"
    message.set_content(
        f"A customer would like to buy this product when it is available.\n\n"
        f"Product: {product['name']}\nColor: {product['color'] or '-'}\n"
        f"Catalog ID: {product['id']}\nSKU: {product['sku']}\n\n"
        f"Customer: {user['name']}\nEmail: {user['email']}\nPhone: {user['phone'] or '-'}\n\n"
        "Please contact this customer when the product is back in stock."
    )
    try:
        send_storefront_email(message)
    except (ValueError, smtplib.SMTPException, OSError):
        app.logger.exception("Failed to send availability request")
        return jsonify({"error": "Your request could not be sent. Please try again later."}), 503
    return jsonify({"message": "Your request has been sent to Thugile. We will contact you when available."})


def product_slug(value):
    """URL-friendly product name, e.g. "Karmughil" -> "karmughil"."""
    return re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-") or "product"


def store_catalog():
    """Public catalog grouped by product name and colour, with a stable page slug."""
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, name, sku, category, size, color, selling_price, discounted_price,
               quantity, image_url, created_at
        FROM products
        WHERE is_archived = 0
        ORDER BY created_at DESC, id DESC
        """
    ).fetchall()
    conn.close()
    grouped = {}
    for product in rows:
        key = (product["name"], product["color"] or "")
        image_variants = product_image_variants(product["name"], product["image_url"] or "")
        item = grouped.setdefault(key, {
            "id": product["id"], "name": product["name"], "sku": product["sku"],
            "category": product["category"] or "Chudidar", "color": product["color"] or "",
            "price": product["selling_price"], "discounted_price": product["discounted_price"] or product["selling_price"],
            "image_url": image_variants[0] if image_variants else webp_image_url(product["image_url"] or ""), "created_at": product["created_at"],
            "available_sizes": [], "sizes": [], "variants": [], "image_variants": image_variants,
            "image_alt": {url: product_image_alt(url, product["name"]) for url in image_variants},
        })
        size = product["size"] or "M"
        if size not in item["sizes"]:
            item["sizes"].append(size)
        if product["quantity"] > 0 and size not in item["available_sizes"]:
            item["available_sizes"].append(size)
            item["variants"].append({
                "id": product["id"],
                "sku": product["sku"],
                "size": size,
                "price": product["selling_price"],
                "stock": product["quantity"],
                "discounted_price": product["discounted_price"] or product["selling_price"],
            })
    # Oldest listing keeps the plain name slug so existing links never move.
    used_slugs = set()
    for item in sorted(grouped.values(), key=lambda entry: entry["id"]):
        slug = product_slug(item["name"])
        if slug in used_slugs:
            slug = product_slug(f'{item["name"]} {item["color"]}')
        base_slug, counter = slug, 2
        while slug in used_slugs:
            slug, counter = f"{base_slug}-{counter}", counter + 1
        used_slugs.add(slug)
        item["slug"] = slug
        item["url"] = f"/shop/p/{slug}"
    for item in grouped.values():
        copy = product_copy(item["name"])
        item["details"] = copy.get("details", "")
        item["color_note"] = copy.get("color_note", "")
        item["office_wear"] = is_office_wear(item)
    return [
        {**product, "size": ", ".join(product["available_sizes"]),
         "in_stock": bool(product["available_sizes"]),
         "sold_out_sizes": [size for size in product["sizes"]
                            if size not in product["available_sizes"]]}
        for product in grouped.values()
    ]


@app.route("/api/store/products")
def storefront_products():
    """Public catalog endpoint. Cost prices and raw stock totals stay private."""
    response = jsonify({"products": catalog_for_collection(request.args.get("collection"))})
    response.headers["Cache-Control"] = "no-store"
    return response


def is_office_wear(product):
    return (
        product["category"].strip().casefold() == "kota checks"
        or product["name"].strip().casefold() in {"pistachio bloom", "lavender haze", "rose wine"}
    )


def catalog_for_collection(collection):
    products = store_catalog()
    key = (collection or "").strip().casefold()
    if key == "office wear":
        return [product for product in products if is_office_wear(product)]
    if key == "soft silk":
        return [product for product in products if product["category"].strip().casefold() == "soft silk"]
    if key == "ethnic wear":
        return [product for product in products if not is_office_wear(product) and product["category"].strip().casefold() != "soft silk"]
    if key == "festive wear":
        return [product for product in products if not is_office_wear(product)]
    if key == "pure cotton collections":
        return [product for product in products if product["category"].strip().casefold() == "pure cotton"]
    return products


@app.route("/api/store/products/<slug>/reviews", methods=["GET", "POST"])
def storefront_product_reviews(slug):
    product = next((item for item in store_catalog() if item["slug"] == slug), None)
    if not product:
        return jsonify({"error": "Product not found."}), 404

    conn = get_connection()
    try:
        variants = conn.execute(
            "SELECT id FROM products WHERE name = ? AND COALESCE(color, '') = ? AND is_archived = 0",
            (product["name"], product["color"] or ""),
        ).fetchall()
        product_ids = {row["id"] for row in variants}
        product_key = (product["name"], product["color"] or "")

        if request.method == "POST":
            user_id = session.get("user_id")
            if not user_id:
                return jsonify({"error": "Please log in to review a product."}), 401
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({"error": "Invalid review."}), 400
            rating = data.get("rating")
            if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
                return jsonify({"error": "Choose a rating from 1 to 5 stars."}), 400
            raw_review_text = data.get("review", "")
            if not isinstance(raw_review_text, str):
                return jsonify({"error": "Review text must be plain text."}), 400
            review_text = raw_review_text.strip()
            if len(review_text) > 800:
                return jsonify({"error": "Reviews must be 800 characters or fewer."}), 400

            completed_orders = conn.execute(
                "SELECT items FROM orders WHERE user_id = ? AND payment_state = 'COMPLETED'",
                (user_id,),
            ).fetchall()
            purchased = False
            for order in completed_orders:
                try:
                    items = json.loads(order["items"] or "[]")
                except (TypeError, ValueError):
                    continue
                if isinstance(items, list) and any(
                    isinstance(item, dict)
                    and isinstance(item.get("product_id"), int)
                    and item.get("product_id") in product_ids
                    for item in items
                ):
                    purchased = True
                    break
            if not purchased:
                return jsonify({"error": "Only customers with a successfully paid order for this product can review it."}), 403

            now = now_iso()
            conn.execute(
                """INSERT INTO product_reviews
                    (user_id, product_name, product_color, rating, review_text, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id, product_name, product_color) DO UPDATE SET
                        rating = excluded.rating, review_text = excluded.review_text, updated_at = excluded.updated_at""",
                (user_id, product_key[0], product_key[1], rating, review_text, now, now),
            )
            conn.commit()

        rows = conn.execute(
            """SELECT r.rating, r.review_text, r.created_at, u.name AS customer_name
               FROM product_reviews r JOIN users u ON u.id = r.user_id
               WHERE r.product_name = ? AND r.product_color = ?
               ORDER BY r.created_at DESC LIMIT 100""",
            product_key,
        ).fetchall()
        can_review = False
        my_review = None
        user_id = session.get("user_id")
        if user_id:
            existing = conn.execute(
                "SELECT rating, review_text FROM product_reviews WHERE user_id = ? AND product_name = ? AND product_color = ?",
                (user_id, *product_key),
            ).fetchone()
            my_review = dict(existing) if existing else None
            if not my_review:
                orders = conn.execute(
                    "SELECT items FROM orders WHERE user_id = ? AND payment_state = 'COMPLETED'",
                    (user_id,),
                ).fetchall()
                for order in orders:
                    try:
                        items = json.loads(order["items"] or "[]")
                    except (TypeError, ValueError):
                        continue
                    if isinstance(items, list) and any(
                        isinstance(item, dict)
                        and isinstance(item.get("product_id"), int)
                        and item.get("product_id") in product_ids for item in items
                    ):
                        can_review = True
                        break

        review_list = [dict(row) for row in rows]
        average = round(sum(row["rating"] for row in review_list) / len(review_list), 1) if review_list else 0
        response = jsonify({
            "average": average,
            "count": len(review_list),
            "reviews": review_list,
            "can_review": can_review,
            "my_review": my_review,
            "logged_in": bool(user_id),
        })
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        conn.close()


# Hand-written copy per product (keyed by lower-case name). Products added later
# from the admin panel fall back to the generated description below.
PRODUCT_COPY = {
    "pista aura": {
        "details": "A green raw silk kurta set in sizes S through 4XL, with a soft sheen and an easy festive feel.",
        "color_note": "Green raw silk kurta set",
    },
    "pista aura - scallop": {
        "details": "A pista-green raw silk kurta shot with fine gold zari stripes, finished with a scalloped keyhole collar and champagne cuffs. It comes with champagne pants and a matching green dupatta painted with soft floral sprays and a woven gold border. Light, festive and easy to wear from morning functions to evening celebrations.",
        "color_note": "Pista green raw silk kurta with champagne pant and floral green dupatta",
    },
    "karmughil": {
        "details": "A pure cotton kurta set in warm brown and orange tones, made for easy everyday wear.",
        "color_note": "Brown and orange pure cotton set",
    },
    "orchid mist": {
        "details": "Soft lavender from top to toe. The textured kurta and matching pants are finished with a sheer dupatta painted with delicate floral sprays and a gold-touched border – quiet, graceful and easy to wear all day.",
        "color_note": "Lavender kurta and pant with floral-printed lavender dupatta",
    },
    "sundown olive": {
        "details": "A light olive kurta with a subtle woven check, set against a sunset-orange pant and a rich orange dupatta with a fine zari stripe and tasselled ends. Bold colour blocking that still feels traditional.",
        "color_note": "Light olive green kurta with orange pant and dupatta",
    },
    "indigo arrows": {
        "details": "A royal navy kurta with a woven arrow motif, paired with champagne pants and a champagne dupatta edged in a deep blue and gold zari border. Polished enough for meetings, festive enough for functions.",
        "color_note": "Royal Navy Blue with champagne pant with blue gold zari",
    },
    "royal teal": {
        "details": "A teal kurta with woven buttis, worn with sandal pants and a statement ivory-and-teal dupatta in a bold printed pattern with a contrast border. A confident pick for celebrations and family gatherings.",
        "color_note": "Teal kurta with sandal pant and printed teal-ivory dupatta",
    },
    "pista royale": {
        "details": "A fresh pista-green collared kurta with tonal embroidery, paired with pink pants and an ivory dupatta covered in hand-painted-style blossoms and a pink border. Light, cheerful and made for daytime events.",
        "color_note": "Pista green kurta with pink pant and floral dupatta",
    },
    "thalir": {
        "details": "Named after a tender new leaf, this lime-green kurta comes with ivory pants and an olive dupatta printed with a Kalamkari-style lotus pattern. Bright, breezy and perfect for everyday occasions.",
        "color_note": "Lime green kurta with ivory pant and olive Kalamkari-style dupatta",
    },
    "purple peacock": {
        "details": "A royal purple kurta with woven kolam-inspired motifs, set with green pants and a green dupatta finished with a wide purple pallu and gold border. Classic temple-town colours for festive days.",
        "color_note": "Purple (kolam) kurta with green pant and green-purple dupatta",
    },
}


def product_copy(name):
    return PRODUCT_COPY.get((name or "").strip().lower(), {})


def product_page_description(product):
    if product.get("details"):
        return product["details"]
    colour = (product.get("color") or "").strip()
    category = (product.get("category") or "Chudidar").strip()
    lead = f"{product['name']} – a {colour.lower()} {category.lower()} set" if colour and colour.lower() != "multi" else f"{product['name']} – a {category.lower()} set"
    return f"{lead} from Thugile & Threads, thoughtfully tailored and packed with care. Shop sizes, fabric details and the size guide."


def product_page_images(product):
    images = product.get("image_variants") or []
    if product.get("image_url") and product["image_url"] not in images:
        images = [product["image_url"], *images]
    return list(dict.fromkeys(images)) or ["/static/storefront/assets/thugile-and-threads-logo.webp"]


@app.route("/shop/p/<slug>")
@app.route("/shop/p/<slug>/")
def product_page(slug):
    catalog = store_catalog()
    if slug == "maragatha-manjal":
        renamed = next((item for item in catalog if item["name"].casefold() == "aavaarampoo"), None)
        if renamed:
            return redirect(url_for("product_page", slug=renamed["slug"]), code=301)
    product_index, product = next(
        ((index, item) for index, item in enumerate(catalog) if item["slug"] == slug),
        (0, None),
    )
    if product is None:
        abort(404)
    base_url = app.config["PUBLIC_BASE_URL"]
    page_url = urljoin(base_url + "/", f"shop/p/{slug}")
    images = product_page_images(product)
    absolute_images = [urljoin(base_url + "/", image.lstrip("/")) for image in images]
    description = product_page_description(product)
    price = product["discounted_price"] or product["price"]
    title = f"{product['name']} | Thugile & Threads"
    g.seo_override = {"title": title, "description": description, "image": absolute_images[0], "type": "product"}
    structured = [
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": product["name"],
            "sku": product.get("sku") or slug,
            "description": description,
            "image": absolute_images,
            "color": product.get("color") or None,
            "category": product.get("category") or "Chudidar",
            "brand": {"@type": "Brand", "name": "Thugile & Threads"},
            "url": page_url,
            "offers": {
                "@type": "Offer",
                "url": page_url,
                "priceCurrency": "INR",
                "price": f"{price:.2f}",
                "availability": "https://schema.org/InStock" if product["in_stock"] else "https://schema.org/OutOfStock",
                "itemCondition": "https://schema.org/NewCondition",
            },
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": base_url + "/"},
                {"@type": "ListItem", "position": 2, "name": "Collections", "item": urljoin(base_url + "/", "shop/collections")},
                {"@type": "ListItem", "position": 3, "name": product["name"], "item": page_url},
            ],
        },
    ]
    structured[0] = {key: value for key, value in structured[0].items() if value is not None}
    json_ld = json.dumps(structured, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    recommendations = sorted(
        (item for item in catalog if item["name"] != product["name"] and item["in_stock"]),
        key=lambda item: (item["category"] != product["category"],
                          item["office_wear"] != product["office_wear"],
                          abs(item["discounted_price"] - product["discounted_price"])),
    )[:4]
    related = []
    for index, item in enumerate(recommendations):
        gallery = product_page_images(item)
        cover_index = (product_index + index) % len(gallery)
        related.append({**item, "image_url": gallery[cover_index]})
    return render_template(
        "product.html",
        product=product,
        images=images,
        description=description,
        product_json_ld=json_ld,
        related=related,
    )


# ---------------------------------------------------------------
# PASSWORD RESET PAGE
# ---------------------------------------------------------------
@app.route("/shop/reset-password")
def reset_password_page():
    return send_from_directory(os.path.join(app.static_folder, "storefront"), "reset-password.html")


# Recovery is scoped to this existing admin, never to a customer or another admin.
PRIMARY_ADMIN = "rvivek0705@gmail.com"
ADMIN_RECOVERY = "narmathaarthi@gmail.com"


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    action = request.form.get("action", "login")
    if request.method == "POST":
        limited = enforce_rate_limit("forgot_password" if action == "recover" else "auth_login")
        if limited is not None:
            return limited
    email = request.form.get("email", "").strip().lower()
    if action == "recover" and request.method == "POST":
        if email == PRIMARY_ADMIN:
            send_password_reset(PRIMARY_ADMIN, admin_recovery=True)
        return render_template("admin_login.html", notice=(
            "If the admin address matches, check the recovery inbox for a link valid for 30 minutes."
        ))

    conn = get_connection()
    try:
        admin = conn.execute(
            "SELECT * FROM users WHERE email = ? AND is_admin = 1", (PRIMARY_ADMIN,)
        ).fetchone()
        can_setup = bool(
            admin and not admin["password_hash"] and admin["google_id"]
            and session.get("user_id") == admin["id"]
            and session.get("admin_google_verified_until", 0) > time.time()
        )
        if request.method == "GET":
            return render_template("admin_login.html", setup=can_setup)
        password = request.form.get("password", "")
        if action == "setup":
            if not can_setup:
                abort(403)
            if len(password) < 15 or password != request.form.get("confirm"):
                return render_template("admin_login.html", setup=True,
                                       error="Use at least 15 characters and match both passwords."), 400
            changed = conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND is_admin = 1 AND password_hash = ''",
                (generate_password_hash(password), admin["id"]),
            )
            if changed.rowcount != 1:
                abort(409)
            conn.execute("UPDATE password_resets SET used = 1 WHERE user_id = ?", (admin["id"],))
            conn.commit()
        elif not (admin and email == PRIMARY_ADMIN and admin["password_hash"]
                  and check_password_hash(admin["password_hash"], password)):
            return render_template("admin_login.html", error="Check your admin email and password."), 401
        establish_user_session(admin)
        return redirect(url_for("dashboard"))
    finally:
        conn.close()


# ---------------------------------------------------------------
# AUTHENTICATION
# ---------------------------------------------------------------
@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""
    if not name or not email or not password:
        return jsonify({"error": "Name, email and password are required."}), 400
    if len(password) < 10:
        return jsonify({"error": "Password must be at least 10 characters."}), 400
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (name, email, phone, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (name, email, phone, generate_password_hash(password), now_iso()),
        )
        conn.commit()
        user = conn.execute("SELECT id, name, email, phone, address, city, pincode FROM users WHERE email = ?", (email,)).fetchone()
        establish_user_session(user)
        return jsonify({"user": {"id": user["id"], "name": user["name"], "email": user["email"], "phone": user["phone"], "address": user["address"] if user["address"] else None, "city": user["city"] if user["city"] else None, "pincode": user["pincode"] if user["pincode"] else None}})
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email or phone already exists."}), 409
    finally:
        conn.close()


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json() or {}
    identifier = (data.get("email") or data.get("phone") or "").strip()
    password = data.get("password") or ""
    if not identifier or not password:
        return jsonify({"error": "Email/phone and password are required."}), 400
    conn = get_connection()
    user = conn.execute(
        "SELECT * FROM users WHERE email = ? OR phone = ?",
        (identifier.lower(), identifier)
    ).fetchone()
    conn.close()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid credentials."}), 401
    establish_user_session(user)
    return jsonify({"user": {"id": user["id"], "name": user["name"], "email": user["email"], "phone": user["phone"], "address": user["address"] if user["address"] else None, "city": user["city"] if user["city"] else None, "pincode": user["pincode"] if user["pincode"] else None}})


@app.route("/api/auth/check-user", methods=["POST"])
def auth_check_user():
    data = request.get_json() or {}
    identifier = (data.get("identifier") or "").strip()
    if not identifier:
        return jsonify({"error": "Email or phone required"}), 400
    conn = get_connection()
    user = conn.execute(
        "SELECT 1 FROM users WHERE email = ? OR phone = ?",
        (identifier.lower(), identifier)
    ).fetchone()
    conn.close()
    if user:
        return jsonify({"exists": True})
    return jsonify({"exists": False})


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/auth/google/config")
def auth_google_config():
    return jsonify({"client_id": get_google_client_id()})


@app.route("/api/auth/google", methods=["POST"])
def auth_google():
    """Handle Sign in with Google using Google Identity Services (GIS).

    The client-side GIS button produces a JWT ID token (credential).
    We verify it with Google on the server and create/update the local user session.
    See: https://codelabs.developers.google.com/codelabs/sign-in-with-google-button
    """
    import requests
    data = request.get_json() or {}
    credential = data.get("credential", "")
    if not credential:
        return jsonify({"error": "Missing Google credential"}), 400
    client_id = get_google_client_id()
    token_info_url = "https://oauth2.googleapis.com/tokeninfo"
    token_response = requests.get(token_info_url, params={"id_token": credential})
    if token_response.status_code != 200:
        return jsonify({"error": "Invalid Google token"}), 401
    token_data = token_response.json()
    google_id = token_data.get("sub", "")
    email = token_data.get("email", "").lower()
    name = token_data.get("name", "")
    if token_data.get("aud") != client_id:
        return jsonify({"error": "Token audience mismatch"}), 401
    if not google_id or not email:
        return jsonify({"error": "Invalid Google user info"}), 401
    conn = get_connection()
    try:
        existing = conn.execute("SELECT * FROM users WHERE google_id = ?", (google_id,)).fetchone()
        if existing:
            user = existing
        else:
            existing_email = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if existing_email:
                conn.execute("UPDATE users SET google_id = ? WHERE email = ?", (google_id, email))
                conn.commit()
                user = existing_email
            else:
                conn.execute(
                    "INSERT INTO users (name, email, password_hash, google_id, created_at) VALUES (?, ?, ?, ?, ?)",
                    (name, email, "", google_id, now_iso()),
                )
                conn.commit()
                user = conn.execute("SELECT * FROM users WHERE google_id = ?", (google_id,)).fetchone()
        establish_user_session(user)
        if (email == PRIMARY_ADMIN and user["is_admin"] and user["email"] == email
                and str(token_data.get("email_verified")).lower() == "true"):
            session["admin_google_verified_until"] = min(
                time.time() + 600, int(token_data.get("iat") or 0) + 600
            )
        if name:
            session["google_name"] = name
    finally:
        conn.close()
    return jsonify({"user": {"id": user["id"], "name": user["name"], "email": user["email"]}})



@app.route("/api/auth/update-profile", methods=["POST"])
def auth_update_profile():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    address = (data.get("address") or "").strip()
    city = (data.get("city") or "").strip()
    pincode = (data.get("pincode") or "").strip()
    if not name or not phone or not address or not city or not pincode:
        return jsonify({"error": "Name, phone, address, city and pincode are required."}), 400
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET name = ?, phone = ?, address = ?, city = ?, pincode = ? WHERE id = ?",
            (name, phone, address, city, pincode, session["user_id"]),
        )
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/user/addresses", methods=["GET"])
def user_addresses_get():
    if "user_id" not in session:
        return jsonify({"addresses": []})
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM user_addresses WHERE user_id = ? ORDER BY is_default DESC, created_at DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return jsonify({"addresses": [dict(row) for row in rows]})


@app.route("/api/user/addresses", methods=["POST"])
@app.route("/api/user/addresses/<int:address_id>", methods=["PATCH"])
def user_addresses_add(address_id=None):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    data = request.get_json(silent=True)
    fields = ("name", "email", "phone", "address", "address_line_2", "city", "pincode")
    if not isinstance(data, dict) or any(not isinstance(data.get(field, ""), str) for field in fields):
        return jsonify({"error": "Invalid address details."}), 400
    name, email, phone, address, address_line_2, city, pincode = (
        data.get(field, "").strip() for field in fields
    )
    if not name or not email or not phone or not address or not city or not pincode:
        return jsonify({"error": "All required address fields are required."}), 400
    conn = get_connection()
    try:
        if address_id is not None:
            if not re.fullmatch(r"[1-9][0-9]{5}", pincode):
                return jsonify({"error": "Enter a valid six-digit shipping PIN code."}), 400
            updated = conn.execute(
                """UPDATE user_addresses
                   SET name = ?, email = ?, phone = ?, address = ?, address_line_2 = ?, city = ?, pincode = ?
                   WHERE id = ? AND user_id = ?""",
                (name, email, phone, address, address_line_2, city, pincode, address_id, session["user_id"]),
            )
            if not updated.rowcount:
                return jsonify({"error": "Address not found"}), 404
            conn.commit()
            return jsonify({"ok": True})
        if data.get("is_default"):
            conn.execute("UPDATE user_addresses SET is_default = 0 WHERE user_id = ?", (session["user_id"],))
        conn.execute(
            "INSERT INTO user_addresses (user_id, name, email, phone, address, address_line_2, city, pincode, is_default, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session["user_id"], name, email, phone, address, address_line_2, city, pincode, 1 if data.get("is_default") else 0, now_iso()),
        )
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/user/addresses/<int:address_id>", methods=["GET"])
def user_addresses_get_single(address_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    conn = get_connection()
    try:
        addr = conn.execute("SELECT * FROM user_addresses WHERE id = ? AND user_id = ?", (address_id, session["user_id"])).fetchone()
        if not addr:
            return jsonify({"error": "Address not found"}), 404
        return jsonify({"address": dict(addr)})
    finally:
        conn.close()


@app.route("/api/user/addresses/<int:address_id>", methods=["DELETE"])
def user_addresses_delete(address_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    conn = get_connection()
    try:
        # Check if address belongs to user
        addr = conn.execute("SELECT id, is_default FROM user_addresses WHERE id = ? AND user_id = ?", (address_id, session["user_id"])).fetchone()
        if not addr:
            return jsonify({"error": "Address not found"}), 404
        # If deleting the default address, we need to set another as default or leave none
        if addr["is_default"]:
            # Try to set another address as default
            other = conn.execute("SELECT id FROM user_addresses WHERE user_id = ? AND id != ? LIMIT 1", (session["user_id"], address_id)).fetchone()
            if other:
                conn.execute("UPDATE user_addresses SET is_default = 1 WHERE id = ?", (other["id"],))
        conn.execute("DELETE FROM user_addresses WHERE id = ?", (address_id,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/user/addresses/<int:address_id>/set-default", methods=["POST"])
def user_addresses_set_default(address_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    conn = get_connection()
    try:
        # Check if address exists and belongs to user
        addr = conn.execute("SELECT id FROM user_addresses WHERE id = ? AND user_id = ?", (address_id, session["user_id"])).fetchone()
        if not addr:
            return jsonify({"error": "Address not found"}), 404
        conn.execute("UPDATE user_addresses SET is_default = 0 WHERE user_id = ?", (session["user_id"],))
        conn.execute("UPDATE user_addresses SET is_default = 1 WHERE id = ?", (address_id,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@app.route("/api/auth/me")
def auth_me():
    if "user_id" not in session:
        return jsonify({"user": None})
    return jsonify({"user": {"id": session["user_id"], "name": session.get("user_name"), "email": session.get("user_email"), "phone": session.get("user_phone"), "address": session.get("user_address"), "city": session.get("user_city"), "pincode": session.get("user_pincode")}})


# ---------------------------------------------------------------
# USER CART & WISHLIST
# ---------------------------------------------------------------
@app.route("/api/user/cart", methods=["GET"])
def user_cart_get():
    if "user_id" not in session:
        return jsonify({"cart": []})
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT c.product_id, p.name, p.size,
               COALESCE(NULLIF(p.discounted_price, 0), p.selling_price) AS price,
               p.image_url, c.qty,
               CASE WHEN p.quantity >= c.qty THEN 1 ELSE 0 END AS available
        FROM user_carts AS c
        JOIN products AS p ON p.id = c.product_id
        WHERE c.user_id = ?
        ORDER BY c.id
        """,
        (session["user_id"],),
    ).fetchall()
    unresolved_count = conn.execute(
        "SELECT COUNT(*) FROM user_carts WHERE user_id = ? AND product_id IS NULL",
        (session["user_id"],),
    ).fetchone()[0]
    conn.close()
    return jsonify({"cart": [dict(row) for row in rows], "unresolved_count": unresolved_count})


@app.route("/api/user/cart", methods=["POST"])
def user_cart_save():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("cart"), list) or len(data["cart"]) > 50:
        return jsonify({"error": "Invalid cart."}), 400

    merged_cart = {}
    for item in data["cart"]:
        if not isinstance(item, dict):
            return jsonify({"error": "Invalid cart item."}), 400
        product_id = item.get("product_id")
        quantity = item.get("qty")
        if (
            isinstance(product_id, bool)
            or not isinstance(product_id, int)
            or product_id < 1
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
        ):
            return jsonify({"error": "Invalid cart item."}), 400
        merged_cart[product_id] = merged_cart.get(product_id, 0) + quantity
        if merged_cart[product_id] > 100:
            return jsonify({"error": "Each product quantity must be 100 or less."}), 400

    conn = get_connection()
    validated_items = []
    for product_id, quantity in merged_cart.items():
        product = conn.execute(
            "SELECT id, name, size, quantity FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if not product or product["quantity"] < quantity:
            conn.close()
            return jsonify({"error": "A cart item is no longer available in the requested quantity."}), 400
        price_row = conn.execute(
            "SELECT COALESCE(NULLIF(discounted_price, 0), selling_price) AS price "
            "FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        validated_items.append((product, price_row["price"], quantity))

    conn.execute("DELETE FROM user_carts WHERE user_id = ?", (session["user_id"],))
    for product, price, quantity in validated_items:
        conn.execute(
            """
            INSERT INTO user_carts (user_id, product_id, product_name, size, price, qty)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                product["id"],
                product["name"],
                product["size"] or "M",
                price,
                quantity,
            ),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/user/wishlist", methods=["GET"])
def user_wishlist_get():
    if "user_id" not in session:
        return jsonify({"wishlist": []})
    conn = get_connection()
    rows = conn.execute(
        "SELECT product_name, price, image_url FROM user_wishlists WHERE user_id = ?",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return jsonify({"wishlist": [dict(row) for row in rows]})


@app.route("/api/user/wishlist", methods=["POST"])
def user_wishlist_save():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    data = request.get_json() or {}
    wishlist = data.get("wishlist", [])
    conn = get_connection()
    conn.execute("DELETE FROM user_wishlists WHERE user_id = ?", (session["user_id"],))
    for item in wishlist:
        conn.execute(
            "INSERT INTO user_wishlists (user_id, product_name, price, image_url) VALUES (?, ?, ?, ?)",
            (session["user_id"], item.get("name", ""), float(item.get("price", 0)), item.get("image_url", "")),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/newsletter/subscribe", methods=["POST"])
def subscribe_newsletter():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return jsonify({"error": "Valid email required"}), 400
    conn = get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO subscribers (email, subscribed_at) VALUES (?, ?)",
            (email, now_iso()),
        )
        conn.commit()
        return jsonify({"ok": True, "message": "Subscribed successfully"})
    finally:
        conn.close()


@app.route("/api/contact", methods=["POST"])
def send_contact_message():
    if not session.get("user_id"):
        return jsonify({"error": "Please sign in to connect."}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Please submit the contact form again."}), 400

    topic = data.get("topic")
    if not isinstance(topic, str) or topic not in CONTACT_TOPICS:
        return jsonify({"error": "Please choose a help topic."}), 400
    name = session.get("user_name") or "Customer"
    email = session.get("user_email") or ""
    if not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email):
        return jsonify({"error": "Please add an email address to your account first."}), 400
    message = data.get("message")
    if not isinstance(message, str) or not message.strip() or len(message) > 5000:
        return jsonify({"error": "Enter a message of up to 5,000 characters."}), 400
    message = message.strip()
    if topic == "Order or delivery":
        number = data.get("order_number")
        if not isinstance(number, str) or not number:
            return jsonify({"error": "Choose an order."}), 400
        conn = get_connection()
        try:
            order = conn.execute(
                "SELECT 1 FROM orders WHERE user_id = ? AND order_number = ?",
                (session["user_id"], number),
            ).fetchone()
        finally:
            conn.close()
        if not order:
            return jsonify({"error": "Choose an order from your account."}), 400
        message = f"Order: {number}\n\n{message}"
    elif CONTACT_TOPICS[topic]:
        detail = data.get("detail")
        if detail not in CONTACT_TOPICS[topic]:
            return jsonify({"error": "Choose a subtopic."}), 400
        message = f"{detail}\n\n{message}"

    recipient = os.environ.get("CONTACT_EMAIL", "thugile.official@gmail.com").strip()
    if not recipient:
        app.logger.error(
            "Contact email configuration is invalid; set CONTACT_EMAIL."
        )
        return jsonify({"error": "Email is temporarily unavailable. Please email us directly."}), 503

    email_message = EmailMessage()
    email_message["Subject"] = f"Website contact: {topic}"
    email_message["To"] = recipient
    email_message["Reply-To"] = email
    email_message.set_content(
        f"Name: {name}\nEmail: {email}\nTopic: {topic}\n\nMessage:\n{message}\n"
    )

    try:
        send_storefront_email(email_message)
    except ValueError:
        app.logger.exception("Contact email configuration is invalid.")
        return jsonify({"error": "Email is temporarily unavailable. Please email us directly."}), 503
    except (smtplib.SMTPException, OSError):
        app.logger.exception("Failed to send a storefront contact message.")
        return jsonify({"error": "We couldn't send your message right now. Please try again or email us directly."}), 502

    return jsonify({"ok": True, "message": "Thank you — your message is on its way."})


@app.route("/api/store/name-suggestions", methods=["POST"])
def suggest_product_name():
    data = request.get_json(silent=True)
    name = data.get("name") if isinstance(data, dict) else None
    if not isinstance(name, str):
        return jsonify({"error": "Please enter a product name."}), 400
    name = name.strip()
    if not name or len(name) > 120 or any(ord(char) < 32 for char in name):
        return jsonify({"error": "Enter a name of 1–120 characters, without line breaks."}), 400
    message = EmailMessage()
    message["To"] = "thugile.official@gmail.com"
    message["Subject"] = "Website product name suggestion"
    message.set_content(f"A visitor suggested this product name:\n\n{name}\n")
    try:
        send_storefront_email(message)
    except (ValueError, smtplib.SMTPException, OSError):
        app.logger.exception("Failed to send product name suggestion")
        return jsonify({"error": "We couldn't send your suggestion. Please try again later."}), 503
    return jsonify({"message": "Thank you! Your name suggestion has been sent to Thugile."})


@app.route("/api/newsletter/subscribers")
def list_subscribers():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    conn = get_connection()
    rows = conn.execute("SELECT email, subscribed_at FROM subscribers ORDER BY subscribed_at DESC").fetchall()
    conn.close()
    return jsonify({"subscribers": [dict(r) for r in rows]})


# ---------------------------------------------------------------
# PASSWORD RESET
# ---------------------------------------------------------------
@app.route("/api/auth/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json(silent=True)
    email = (data.get("email") or "").strip().lower() if isinstance(data, dict) else ""
    if not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email):
        return jsonify({"error": "Enter a valid email address."}), 400

    send_password_reset(email)
    return jsonify({
        "ok": True,
        "message": "If an account exists for that email, a password reset link will be sent.",
    })


def send_password_reset(email, *, admin_recovery=False):
    conn = get_connection()
    try:
        user = conn.execute(
            "SELECT id, email, is_admin FROM users WHERE email = ?", (email,)
        ).fetchone()
        if admin_recovery and not (user and user["is_admin"] and email == PRIMARY_ADMIN):
            return
        if user:
            token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            expires = (
                datetime.now(timezone.utc) + timedelta(minutes=30)
            ).replace(tzinfo=None).isoformat()
            conn.execute(
                "UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0",
                (user["id"],),
            )
            conn.execute(
                """
                INSERT INTO password_resets (user_id, token, expires_at, used, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (user["id"], token_hash, expires, now_iso()),
            )
            conn.commit()
            reset_link = (
                f"{app.config['PUBLIC_BASE_URL']}/shop/reset-password"
                f"?token={quote(token, safe='')}"
            )
            message = EmailMessage()
            message["To"] = ADMIN_RECOVERY if admin_recovery else user["email"]
            message["Subject"] = "Reset your Thugile & Threads password"
            message.set_content(
                "We received a request to reset the password for your Thugile & Threads account.\n\n"
                f"Use this link within 30 minutes to choose a new password:\n{reset_link}\n\n"
                "If you did not request this, you can ignore this email. Your password will not change."
            )
            try:
                send_storefront_email(message)
            except ValueError:
                app.logger.exception("Password-reset email configuration is invalid.")
                conn.execute(
                    "UPDATE password_resets SET used = 1 WHERE token = ?",
                    (token_hash,),
                )
                conn.commit()
            except (smtplib.SMTPException, OSError):
                app.logger.exception("Failed to send a password-reset email.")
                conn.execute(
                    "UPDATE password_resets SET used = 1 WHERE token = ?",
                    (token_hash,),
                )
                conn.commit()
    finally:
        conn.close()


@app.route("/api/auth/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid or expired reset token."}), 400
    token = (data.get("token") or "").strip()
    new_password = data.get("password") or ""
    if not token or not new_password:
        return jsonify({"error": "Token and password are required."}), 400
    if len(new_password) < 10:
        return jsonify({"error": "Password must be at least 10 characters."}), 400
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """
            SELECT id, user_id FROM password_resets
            WHERE token = ? AND used = 0 AND expires_at > ?
            """,
            (token_hash, now_iso()),
        ).fetchone()
        if not row:
            conn.rollback()
            return jsonify({"error": "Invalid or expired reset token."}), 400
        updated = conn.execute(
            """
            UPDATE password_resets SET used = 1
            WHERE id = ? AND used = 0 AND expires_at > ?
            """,
            (row["id"], now_iso()),
        )
        if updated.rowcount != 1:
            conn.rollback()
            return jsonify({"error": "Invalid or expired reset token."}), 400
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_password), row["user_id"]),
        )
        conn.execute(
            "UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0",
            (row["user_id"],),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"ok": True, "message": "Password reset successfully"})


# ---------------------------------------------------------------
# ORDERS
# ---------------------------------------------------------------
def get_cashfree_settings():
    environment = os.environ.get("CASHFREE_ENV", "production").strip().lower()
    if environment == "sandbox":
        api_base = "https://sandbox.cashfree.com/pg"
    elif environment == "production":
        api_base = "https://api.cashfree.com/pg"
    else:
        raise RuntimeError("CASHFREE_ENV must be either 'sandbox' or 'production'.")

    credentials = {
        "client_id": os.environ.get("CASHFREE_APP_ID", "").strip(),
        "client_secret": os.environ.get("CASHFREE_SECRET_KEY", "").strip(),
    }
    if not all(credentials.values()):
        raise RuntimeError(
            "Cashfree is not configured. Set CASHFREE_APP_ID and CASHFREE_SECRET_KEY."
        )
    public_base_url = os.environ.get("CASHFREE_REDIRECT_BASE_URL", "").strip()
    if public_base_url:
        parsed = urlparse(public_base_url)
        local_sandbox_url = (
            environment == "sandbox"
            and parsed.scheme == "http"
            and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        )
        if (
            (parsed.scheme != "https" and not local_sandbox_url)
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError(
                "CASHFREE_REDIRECT_BASE_URL must be an HTTPS URL. "
                "Sandbox may use an HTTP localhost URL."
            )
    return api_base, credentials, environment


def cashfree_api_headers(credentials):
    return {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "x-client-id": credentials["client_id"],
        "x-client-secret": credentials["client_secret"],
        "x-api-version": "2025-01-01",
    }


def cashfree_error_details(error):
    response = error.response
    if response is None:
        return None
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    details = {"status": response.status_code}
    for key in ("code", "type", "message"):
        value = payload.get(key)
        if isinstance(value, str):
            value = " ".join(value.split())[:250]
            if key == "message":
                value = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[redacted]", value)
                value = re.sub(r"\b\d{7,}\b", "[redacted]", value)
            details[key] = value
    return details


def cashfree_callback_url(endpoint, **values):
    redirect_path = url_for(endpoint, **values)
    public_base_url = os.environ.get("CASHFREE_REDIRECT_BASE_URL", "").strip()
    if public_base_url:
        return urljoin(public_base_url.rstrip("/") + "/", redirect_path.lstrip("/"))
    return url_for(endpoint, _external=True, **values)


def build_order_items(raw_items):
    if not isinstance(raw_items, list) or not raw_items or len(raw_items) > 50:
        raise ValueError("Your cart is empty or contains too many items.")

    merged_items = {}
    for item in raw_items:
        if not isinstance(item, dict):
            raise ValueError("Invalid cart item.")
        product_id = item.get("product_id")
        quantity = item.get("qty")
        if (
            isinstance(product_id, bool)
            or not isinstance(product_id, int)
            or product_id < 1
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 1
        ):
            raise ValueError("Invalid cart item.")
        merged_items[product_id] = merged_items.get(product_id, 0) + quantity
        if merged_items[product_id] > 100:
            raise ValueError("Each product quantity must be 100 or less.")

    conn = get_connection()
    order_items = []
    total = Decimal("0")
    try:
        for product_id, quantity in merged_items.items():
            product = conn.execute(
                """
                SELECT id, name, sku, color, size, discounted_price, selling_price, quantity
                FROM products
                WHERE id = ? AND is_archived = 0
                """,
                (product_id,),
            ).fetchone()
            if not product or quantity > product["quantity"]:
                raise ValueError("A cart item is no longer available in the requested quantity.")

            name = product["name"]
            size = product["size"] or "M"
            unit_price = Decimal(str(product["discounted_price"] or product["selling_price"]))
            if not unit_price.is_finite() or unit_price <= 0:
                raise ValueError(f"{name} has an invalid price.")
            total += unit_price * quantity
            order_items.append({
                "product_id": product["id"],
                "sku": product["sku"],
                "name": name,
                "color": product["color"],
                "size": size,
                "qty": quantity,
                "unit_price": float(unit_price),
            })
    except InvalidOperation as error:
        raise ValueError("A cart item has an invalid price.") from error
    finally:
        conn.close()

    total = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if total < Decimal("1.00"):
        raise ValueError("Cashfree checkout requires an order total of at least \u20b91.")
    return order_items, total


def monthly_discount_code():
    month = datetime.now(timezone(timedelta(hours=5, minutes=30))).month
    return (
        "PONGJAN10", "THAIFEB10", "PANGMAR10", "PUTHAPR10",
        "CHITMAY10", "VAIKJUN10", "AADIJUL10", "POOJAUG10",
        "NAVASEP10", "DEEPOCT10", "KARTNOV10", "VAIKDEC10",
    )[month - 1]


def first_order_discount_enabled():
    return os.environ.get("FIRST_ORDER_DISCOUNT_ENABLED", "").strip().lower() in {"1", "true"}


def apply_first_order_discount(conn, user_id, code, items, subtotal):
    if not code:
        return items, subtotal, Decimal("0"), None
    if not first_order_discount_enabled():
        raise ValueError("The first-order discount is currently unavailable.")
    current_code = monthly_discount_code()
    if not isinstance(code, str) or code.strip().upper() != current_code:
        raise ValueError("This discount code is invalid or has expired.")
    if conn.execute(
        "SELECT 1 FROM orders WHERE user_id = ? AND "
        "(payment_state = 'COMPLETED' OR (discount_code IS NOT NULL AND payment_state = 'PENDING')) LIMIT 1",
        (user_id,),
    ).fetchone():
        raise ValueError("This offer is for your first order only. A completed order or discounted payment already exists.")
    # Keep precise unit prices so multiple quantities reconcile with the rounded paid total.
    discounted = [{**item, "unit_price": float(Decimal(str(item["unit_price"])) * Decimal("0.90"))} for item in items]
    total = (subtotal * Decimal("0.90")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if total < Decimal("1.00"):
        raise ValueError("The discounted order total must be at least ₹1.")
    return discounted, total, subtotal - total, current_code


@app.route("/api/store/discount-offer")
def discount_offer():
    eligible = first_order_discount_enabled()
    if eligible and "user_id" in session:
        conn = get_connection()
        try:
            eligible = conn.execute("SELECT 1 FROM orders WHERE user_id = ? LIMIT 1", (session["user_id"],)).fetchone() is None
        finally:
            conn.close()
    code = monthly_discount_code() if eligible and "user_id" in session else None
    response = jsonify({"code": code, "eligible": eligible})
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/api/store/discount/validate", methods=["POST"])
def validate_discount():
    if not first_order_discount_enabled():
        return jsonify({"error": "The first-order discount is currently unavailable."}), 400
    if "user_id" not in session:
        return jsonify({"error": "Please sign in to apply your first-order discount."}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.get("code"):
        return jsonify({"error": "Enter a discount code."}), 400
    try:
        items, subtotal = build_order_items(data.get("items"))
        if pack_rate(sum(item["qty"] for item in items)):
            raise ValueError("Your automatic pack discount is already applied.")
        conn = get_connection()
        try:
            _, total, discount, code = apply_first_order_discount(conn, session["user_id"], data["code"], items, subtotal)
        finally:
            conn.close()
        return jsonify({"code": code, "subtotal": float(subtotal), "discount": float(discount), "total": float(total)})
    except ValueError as error:
        return jsonify({"error": str(error)}), 400


@app.route("/api/orders", methods=["GET"])
def orders_get():
    if "user_id" not in session:
        return jsonify({"orders": []})
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    response = jsonify({"orders": [dict(row) for row in rows]})
    response.headers["Cache-Control"] = "private, no-store"
    return response


def checkout_address(conn, user_id, address_id):
    if type(address_id) is not int or not 0 < address_id < 2**63:
        raise ValueError("Choose a valid shipping address before paying.")
    address = conn.execute(
        "SELECT name, email, phone, address, address_line_2, city, pincode "
        "FROM user_addresses WHERE id = ? AND user_id = ?", (address_id, user_id),
    ).fetchone()
    if address is None:
        raise ValueError("Choose a valid shipping address before paying.")
    return address


def pack_rate(count):
    if 6 <= count <= 10:
        return 20
    if 4 <= count <= 5:
        return 15
    return 10 if count == 3 else 0


def checkout_totals(conn, user_id, address, code, items, subtotal):
    count = sum(item["qty"] for item in items)
    rate = pack_rate(count)
    if rate:
        if code:
            raise ValueError("Remove your code to use the automatic pack discount.")
        factor = Decimal(100 - rate) / 100
        items = [{**item, "unit_price": float(Decimal(str(item["unit_price"])) * factor)}
                 for item in items]
        merchandise = (subtotal * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        discount = subtotal - merchandise
        if merchandise < 1:
            raise ValueError("The discounted order total must be at least ₹1.")
    else:
        items, merchandise, discount, code = apply_first_order_discount(
            conn, user_id, code, items, subtotal
        )
    shipping = shipping_charge(address["pincode"], count, merchandise)
    return items, merchandise, discount, code, shipping


@app.post("/api/store/delivery")
def product_delivery():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("pincode"), str):
        return jsonify(error="Enter a six-digit PIN code."), 400
    try:
        items, subtotal = build_order_items(data.get("items"))
        _, _, _, _, shipping = checkout_totals(None, None, data, None, items, subtotal)
        region = postal_region(data["pincode"].strip())
        return jsonify(shipping=float(shipping), delivery=delivery_window(data["pincode"]), region=region)
    except ValueError as error:
        return jsonify(error=str(error)), 400


@app.route("/api/store/checkout/quote", methods=["POST"])
def checkout_quote():
    if "user_id" not in session:
        return jsonify({"error": "Please sign in to view your checkout total."}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid checkout request."}), 400
    try:
        items, subtotal = build_order_items(data.get("items"))
        conn = get_connection()
        try:
            address = checkout_address(conn, session["user_id"], data.get("address_id"))
            _, merchandise, discount, _, shipping = checkout_totals(
                conn, session["user_id"], address, data.get("discount_code"), items, subtotal
            )
        finally:
            conn.close()
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    quote = {"merchandise": float(merchandise), "shipping": float(shipping),
             "total": float(merchandise + shipping)}
    if data.get("include_delivery"):
        quote.update(delivery=delivery_window(address["pincode"]), discount=float(discount),
                     pack_rate=pack_rate(sum(item["qty"] for item in items)))
    response = jsonify(quote)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def paid_order(conn, number):
    if not isinstance(number, str) or not session.get("user_id"):
        return None
    return conn.execute(
        "SELECT * FROM orders WHERE order_number=? AND user_id=? AND payment_state='COMPLETED'",
        (number, session["user_id"]),
    ).fetchone()


def shipment_offer(conn, order):
    if (not order or order["shipment_parent"] or order["fulfillment_status"] != "Ordered"
            or order["status"] != "confirmed"
            or not order["paid_at"] or order["tracking_details"]
            or datetime.fromisoformat(order["paid_at"]) < datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=15)):
        return None
    if conn.execute("SELECT 1 FROM orders WHERE shipment_parent=? AND payment_state IN ('PENDING','COMPLETED')",
                    (order["order_number"],)).fetchone():
        return None
    bought = json.loads(order["items"])
    names = {item["name"] for item in bought}
    choices = conn.execute("""
        SELECT id, name, size, color, image_url, COALESCE(NULLIF(discounted_price,0),selling_price) AS price
        FROM products WHERE quantity>0 AND is_archived=0
        ORDER BY category IS (SELECT category FROM products WHERE id=?) DESC,
                 size=? DESC, ABS(COALESCE(NULLIF(discounted_price,0),selling_price)-?), id
    """, (bought[0]["product_id"], bought[0]["size"], bought[0]["unit_price"])).fetchall()
    match = next((p for p in choices if p["name"] not in names and p["price"] > 0), None)
    if not match:
        return None
    variants = {}
    for p in choices:
        if (p["name"], p["color"]) == (match["name"], match["color"]) and p["price"] > 0:
            size = p["size"] or "M"
            variants.setdefault(size, dict(id=p["id"], size=size, price=p["price"]))
    images = product_image_variants(match["name"], match["image_url"])
    return dict(name=match["name"], image=images[0] if images else "", variants=list(variants.values()),
                expires=(datetime.fromisoformat(order["paid_at"]) + timedelta(minutes=15)).isoformat()+"Z")


@app.route("/api/store/thank-you/<number>", methods=["GET", "POST"])
def thank_you(number):
    conn = get_connection()
    try:
        order = paid_order(conn, number)
        if not order:
            abort(404)
        if request.method == "POST":
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or any(not isinstance(data.get(key, ""), str)
                                                for key in ("reason", "hesitation")):
                return jsonify(error="Invalid response."), 400
            answers = [data.get(key, "").strip() for key in ("reason", "hesitation")]
            if not any(answers) or any(len(answer) > 500 for answer in answers):
                return jsonify(error="Answer at least one question, up to 500 characters each."), 400
            with conn:
                conn.execute("INSERT OR IGNORE INTO order_feedback VALUES (?, ?, ?, ?)",
                             (order["id"], *answers, now_iso()))
            return jsonify(ok=True)
        answered = conn.execute("SELECT 1 FROM order_feedback WHERE order_id=?", (order["id"],)).fetchone()
        response = jsonify(offer=shipment_offer(conn, order), survey=not answered and not order["shipment_parent"],
                           parent=order["shipment_parent"])
        response.headers["Cache-Control"] = "private, no-store"
        return response
    finally:
        conn.close()


@app.route("/api/payments/cashfree", methods=["POST"])
def cashfree_create_payment():
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid payment request."}), 400
    try:
        api_base, credentials, environment = get_cashfree_settings()
        items, total = build_order_items(data.get("items"))
        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            parent = data.get("shipment_parent")
            if parent is not None:
                order = paid_order(conn, parent)
                offer = shipment_offer(conn, order)
                if (not offer or len(items) != 1 or items[0]["qty"] != 1 or data.get("discount_code")
                        or not any(v["id"] == items[0]["product_id"] and v["price"] == float(total)
                                   for v in offer["variants"]) or "quoted_total" not in data):
                    raise ValueError("This add-on is no longer available. Your original order is confirmed.")
                address = json.loads(order["shipping_address_json"])
                merchandise, discount, discount_code, shipping = total, Decimal(0), None, Decimal(0)
            else:
                address = checkout_address(conn, session["user_id"], data.get("address_id"))
                items, merchandise, discount, discount_code, shipping = checkout_totals(
                    conn, session["user_id"], address, data.get("discount_code"), items, total
                )
            total = merchandise + shipping
            if "quoted_total" in data and data["quoted_total"] != float(total):
                raise ValueError("Your checkout total changed. Review the updated total before paying.")
            order_number = f"TNT-{uuid.uuid4().hex}"
            return_url = cashfree_callback_url("cashfree_payment_return", order_id=order_number)
            notify_url = cashfree_callback_url("cashfree_payment_webhook")
            conn.execute(
                """INSERT INTO orders
                    (user_id, order_number, cashfree_order_id, total_amount, status,
                     payment_state, shipping_address_json, items, created_at, discount_code,
                     discount_amount, shipping_charge, shipment_parent)
                VALUES (?, ?, ?, ?, 'pending', 'PENDING', ?, ?, ?, ?, ?, ?, ?)""",
                (session["user_id"], order_number, order_number, float(total),
                 json.dumps(dict(address)), json.dumps(items), now_iso(), discount_code,
                 float(discount), float(shipping), parent),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        response = requests.post(
            f"{api_base}/orders",
            json={
                "order_id": order_number,
                "order_amount": float(total),
                "order_currency": "INR",
                **({"order_expiry_time": (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat(timespec="seconds")} if parent else {}),
                "customer_details": {
                    "customer_id": f"user_{session['user_id']}",
                    "customer_name": address["name"],
                    "customer_email": address["email"],
                    "customer_phone": re.sub(r"\D", "", address["phone"] or ""),
                },
                "order_meta": {
                    "return_url": return_url,
                    **({"notify_url": notify_url} if urlparse(notify_url).scheme == "https" else {}),
                },
            },
            headers=cashfree_api_headers(credentials),
            timeout=20,
        )
        response.raise_for_status()
        payment_data = response.json()
        if not isinstance(payment_data, dict):
            raise ValueError("Cashfree payment response was invalid.")
        payment_session_id = payment_data.get("payment_session_id")
        if payment_data.get("order_id") != order_number or not isinstance(payment_session_id, str) or not payment_session_id:
            raise ValueError("Cashfree did not return a valid payment session.")

        conn = get_connection()
        conn.execute(
            "UPDATE orders SET cashfree_order_id = ? WHERE order_number = ? AND user_id = ?",
            (payment_data["order_id"], order_number, session["user_id"]),
        )
        conn.commit()
        conn.close()
        return jsonify({
            "merchant_order_id": order_number,
            "payment_session_id": payment_session_id,
            "cashfree_mode": environment,
        })
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except ValueError as error:
        if "order_number" not in locals():
            return jsonify({"error": str(error)}), 400
        app.logger.exception("Cashfree payment initiation failed")
        conn = get_connection()
        conn.execute(
            "UPDATE orders SET status = 'payment_failed', payment_state = 'FAILED' "
            "WHERE order_number = ? AND user_id = ? AND payment_state = 'PENDING'",
            (order_number, session["user_id"]),
        )
        conn.commit()
        conn.close()
        return jsonify({"error": "We could not start Cashfree checkout. Please try again."}), 502
    except requests.RequestException as error:
        details = cashfree_error_details(error)
        if details:
            app.logger.error("Cashfree order API rejected request: %s", details)
        app.logger.exception("Cashfree payment initiation failed")
        if "order_number" in locals():
            conn = get_connection()
            conn.execute(
                "UPDATE orders SET status = 'payment_failed', payment_state = 'FAILED' "
                "WHERE order_number = ? AND user_id = ? AND payment_state = 'PENDING'",
                (order_number, session["user_id"]),
            )
            conn.commit()
            conn.close()
        return jsonify({"error": "We could not start Cashfree checkout. Please try again."}), 502


def record_order_sales(conn, order_id, deduct_inventory=False):
    """Import paid order snapshots once; optionally decrement sold stock once."""
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not order or order["payment_state"] != "COMPLETED":
        return 0
    items = json.loads(order["items"])
    if not isinstance(items, list) or not items:
        raise ValueError("Completed order has no valid items.")
    address = json.loads(order["shipping_address_json"] or "{}")
    if not isinstance(address, dict):
        raise ValueError("Completed order has an invalid address snapshot.")
    user = conn.execute("SELECT name FROM users WHERE id = ?", (order["user_id"],)).fetchone()
    customer = address.get("name") or (user["name"] if user else "")
    validated = []
    total = Decimal("0")
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError("Completed order has an invalid item snapshot.")
        quantity = item.get("qty")
        price = Decimal(str(item.get("unit_price", item.get("price"))))
        if (isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1
                or not price.is_finite() or price <= 0):
            raise ValueError("Completed order has an invalid quantity or recorded price.")
        product = conn.execute("SELECT id, name FROM products WHERE id = ?",
                               (item.get("product_id"),)).fetchone()
        # Use stored order details when a historical product was deleted or had no ID.
        name = item.get("name") or (product["name"] if product else None)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Completed order has no product name snapshot.")
        validated.append((product["id"] if product else None, quantity, float(price),
                          customer, order["created_at"], order_id, index, name))
        total += price * quantity
    total += Decimal(str(order["shipping_charge"]))
    recorded_total = Decimal(str(order["total_amount"]))
    if (not recorded_total.is_finite()
            or total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) != recorded_total):
        raise ValueError("Completed order item amounts do not match the paid total.")
    count = 0
    for values in validated:
        cursor = conn.execute(
            "INSERT INTO sales "
            "(product_id, quantity, selling_price, customer, date, order_id, order_item_index, product_name) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(order_id, order_item_index) DO NOTHING", values,
        )
        count += cursor.rowcount
        if deduct_inventory and cursor.rowcount and values[0] is not None:
            stock_cursor = conn.execute(
                "UPDATE products SET quantity = MAX(0, quantity - ?) WHERE id = ?",
                (values[1], values[0]),
            )
            if stock_cursor.rowcount == 0:
                app.logger.warning(
                    "Could not decrement inventory for product %s from completed order %s",
                    values[0], order_id,
                )
    return count


def synchronize_completed_order_sales():
    conn = get_connection()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            orders = conn.execute("SELECT id FROM orders WHERE payment_state = 'COMPLETED'").fetchall()
            for order in orders:
                conn.execute("SAVEPOINT order_sales_import")
                try:
                    record_order_sales(conn, order["id"])
                except (ValueError, TypeError, InvalidOperation, sqlite3.IntegrityError):
                    conn.execute("ROLLBACK TO order_sales_import")
                    app.logger.warning("Skipped sales import for order id %s: invalid snapshot",
                                       order["id"])
                finally:
                    conn.execute("RELEASE order_sales_import")
    except sqlite3.Error:
        app.logger.exception("Completed order sales import unavailable; startup will continue")
    finally:
        conn.close()


synchronize_completed_order_sales()


def send_order_confirmation_emails(order_id):
    """Deliver each queued copy independently, including on repeated payment checks."""
    conn = get_connection()
    try:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        for audience in ("customer", "store"):
            claim = time.time()
            with conn:
                delivery = conn.execute(
                    """UPDATE order_confirmation_emails SET claimed_at = ?
                       WHERE order_id = ? AND audience = ? AND sent_at IS NULL
                         AND (claimed_at IS NULL OR claimed_at < ?)""",
                    (claim, order_id, audience, claim - 300),
                )
            if not delivery.rowcount:
                continue
            sent_at = None
            try:
                send_storefront_email(order_confirmation_message(order, audience), timeout=5)
                sent_at = now_iso()
            except (OSError, ValueError, TypeError, InvalidOperation) as error:
                app.logger.warning("Order email failed for order %s (%s): %s",
                                   order_id, audience, type(error).__name__)
            finally:
                with conn:
                    conn.execute(
                        """UPDATE order_confirmation_emails SET sent_at = ?, claimed_at = NULL
                           WHERE order_id = ? AND audience = ? AND claimed_at = ?""",
                        (sent_at, order_id, audience, claim),
                    )
        return conn.execute(
            "SELECT 1 FROM order_confirmation_emails WHERE order_id = ? AND sent_at IS NULL",
            (order_id,),
        ).fetchone() is None
    finally:
        conn.close()


def order_confirmation_message(order, audience):
    address = json.loads(order["shipping_address_json"])
    items = json.loads(order["items"])
    store_copy = audience == "store"
    message = EmailMessage()
    message["To"] = Address(addr_spec="thugile.official@gmail.com" if store_copy else address["email"])
    message["Subject"] = f"{'New paid order' if store_copy else 'Order confirmed'} | {order['order_number']}"
    lines = [
        "A paid order is ready to fulfil." if store_copy else f"Thank you for your order, {address['name']}.",
        "",
        f"Order: {order['order_number']}",
        *([f"Ship together with: {order['shipment_parent']}"] if order["shipment_parent"] else []),
        f"Placed: {order['created_at']}",
        "Payment: Confirmed",
        "",
        "Items",
    ]
    for item in items:
        unit_price = Decimal(str(item["unit_price"]))
        details = " / ".join(str(item[key]) for key in ("sku", "size", "color") if item.get(key))
        lines.append(f"- {item['name']} ({details}) × {item['qty']} at ₹{unit_price:,.2f} each")
    lines.extend([
        "",
        f"Discount already included: ₹{order['discount_amount']:,.2f}",
        f"Shipping: ₹{order['shipping_charge']:,.2f}",
        f"Total paid: ₹{order['total_amount']:,.2f}",
        "",
        "Delivery details",
        *(address[key] for key in ("name", "email", "phone", "address", "address_line_2", "city", "pincode")
          if address.get(key)),
    ])
    message.set_content("\n".join(lines))
    return message


def send_order_shipping_email(order_id, tracking_details):
    """Send one customer notice per order and saved tracking value."""
    conn = get_connection()
    sent_at = None
    try:
        claim = time.time()
        with conn:
            delivery = conn.execute(
                """UPDATE order_shipping_emails SET claimed_at = ?
                   WHERE order_id = ? AND tracking_details = ? AND sent_at IS NULL
                     AND (claimed_at IS NULL OR claimed_at < ?)
                     AND EXISTS (SELECT 1 FROM orders WHERE id = ?
                                 AND fulfillment_status = 'Shipped' AND tracking_details = ?)""",
                (claim, order_id, tracking_details, claim - 300, order_id, tracking_details),
            )
            if not delivery.rowcount:
                existing = conn.execute(
                    """SELECT sent_at IS NOT NULL FROM order_shipping_emails
                       WHERE order_id = ? AND tracking_details = ?""",
                    (order_id, tracking_details),
                ).fetchone()
                return existing is not None and bool(existing[0])
            order = conn.execute(
                "SELECT order_number, shipping_address_json FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
        try:
            address = json.loads(order["shipping_address_json"] or "{}")
            message = EmailMessage()
            message["To"] = Address(addr_spec=address.get("email") or "")
            message["Subject"] = f"Your order has shipped | {order['order_number']}"
            message.set_content(
                f"Hello {address.get('name') or 'there'},\n\n"
                f"Your Thugile & Threads order {order['order_number']} has shipped with India Post.\n\n"
                f"Postal tracking details:\n{tracking_details}\n\n"
                "You can also find these details under My Orders.\n"
            )
            send_storefront_email(message, timeout=5)
            sent_at = now_iso()
        except (OSError, ValueError, TypeError, AttributeError) as error:
            app.logger.warning("Shipping email failed for order %s: %s", order_id, type(error).__name__)
        finally:
            with conn:
                conn.execute(
                    """UPDATE order_shipping_emails SET sent_at = ?, claimed_at = NULL
                       WHERE order_id = ? AND tracking_details = ? AND claimed_at = ?""",
                    (sent_at, order_id, tracking_details, claim),
                )
        return sent_at is not None
    finally:
        conn.close()


@app.route("/api/payments/cashfree/<merchant_order_id>/status")
def cashfree_payment_status(merchant_order_id):
    if "user_id" not in session:
        return jsonify({"error": "Not authenticated"}), 401
    return verify_cashfree_order(merchant_order_id, user_id=session["user_id"])


@app.route("/api/payments/cashfree/webhook", methods=["POST"])
def cashfree_payment_webhook():
    try:
        _, credentials, _ = get_cashfree_settings()
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    raw_body = request.get_data()
    timestamp = request.headers.get("x-webhook-timestamp", "")
    signature = request.headers.get("x-webhook-signature", "")
    expected = base64.b64encode(hmac.digest(
        credentials["client_secret"].encode(), timestamp.encode() + raw_body, "sha256"
    ))
    if not timestamp or not hmac.compare_digest(expected, signature.encode()):
        return jsonify({"error": "Invalid webhook signature."}), 401
    event = request.get_json(silent=True)
    if not isinstance(event, dict):
        return jsonify({"error": "Invalid webhook payload."}), 400
    if event.get("type") != "PAYMENT_SUCCESS_WEBHOOK":
        return jsonify({"received": True})
    data = event.get("data")
    order = data.get("order") if isinstance(data, dict) else None
    order_id = order.get("order_id") if isinstance(order, dict) else None
    if not isinstance(order_id, str) or not re.fullmatch(r"TNT-[a-f0-9]{32}", order_id):
        return jsonify({"received": True})
    result = verify_cashfree_order(order_id, webhook=True)
    if isinstance(result, tuple) and result[1] == 404:
        return jsonify({"received": True})
    return result


def cashfree_status_response(order, state, webhook):
    if state == "COMPLETED":
        try:
            if not send_order_confirmation_emails(order["id"]) and webhook:
                return jsonify({"error": "Order confirmed. Email delivery is pending."}), 503
        except sqlite3.Error:
            app.logger.exception("Order email queue unavailable for order id %s", order["id"])
            if webhook:
                return jsonify({"error": "Order email delivery is pending."}), 503
    elif webhook and state == "PENDING":
        return jsonify({"error": "Cashfree payment verification is pending."}), 503
    return jsonify({"order_number": order["order_number"], "state": state})


def verify_cashfree_order(merchant_order_id, user_id=None, *, webhook=False):
    if not re.fullmatch(r"TNT-[a-f0-9]{32}", merchant_order_id):
        return jsonify({"error": "Order not found."}), 404

    conn = get_connection()
    order = conn.execute(
        "SELECT id, user_id, order_number, total_amount, status, payment_state, shipment_parent "
        "FROM orders WHERE order_number = ? AND (? IS NULL OR user_id = ?)",
        (merchant_order_id, user_id, user_id),
    ).fetchone()
    conn.close()
    if not order:
        return jsonify({"error": "Order not found."}), 404
    if order["payment_state"] == "COMPLETED":
        conn = get_connection()
        try:
            with conn:
                record_order_sales(conn, order["id"])
        except (ValueError, TypeError, InvalidOperation, sqlite3.Error):
            app.logger.warning("Sales import unavailable for completed order id %s", order["id"])
        finally:
            conn.close()
        return cashfree_status_response(order, "COMPLETED", webhook)

    try:
        api_base, credentials, _ = get_cashfree_settings()
        response = requests.get(
            f"{api_base}/orders/{merchant_order_id}",
            headers=cashfree_api_headers(credentials),
            timeout=15,
        )
        response.raise_for_status()
        payment_data = response.json()
        if not isinstance(payment_data, dict):
            raise ValueError("Cashfree order status response was invalid.")
        cashfree_status = payment_data.get("order_status")
        if payment_data.get("order_id") != merchant_order_id or cashfree_status not in {
            "ACTIVE", "PAID", "EXPIRED", "TERMINATED",
        }:
            raise ValueError("Cashfree returned an unrecognized order.")
        if cashfree_status == "PAID":
            try:
                paid_amount = Decimal(str(payment_data.get("order_amount")))
            except InvalidOperation as error:
                raise ValueError("Cashfree returned an invalid order amount.") from error
            if (
                not paid_amount.is_finite()
                or payment_data.get("order_currency") != "INR"
                or paid_amount != Decimal(str(order["total_amount"]))
            ):
                app.logger.error("Cashfree amount mismatch for order %s", merchant_order_id)
                return jsonify({"error": "Payment verification failed. Contact support."}), 502

        payment_state = {
            "PAID": "COMPLETED",
            "ACTIVE": "PENDING",
            "EXPIRED": "FAILED",
            "TERMINATED": "FAILED",
        }[cashfree_status]
        order_status = {
            "COMPLETED": "confirmed",
            "FAILED": "payment_failed",
            "PENDING": "pending",
        }[payment_state]
        conn = get_connection()
        try:
            with conn:
                changed = conn.execute(
                    """
                    UPDATE orders
                    SET payment_state = ?, status = ?, cashfree_order_id = ?,
                        paid_at = CASE WHEN ? = 'COMPLETED' THEN ? ELSE paid_at END
                    WHERE id = ? AND user_id = ? AND payment_state != 'COMPLETED'
                    """,
                    (payment_state, order_status, merchant_order_id, payment_state, now_iso(), order["id"], order["user_id"]),
                )
                if payment_state == "COMPLETED" and changed.rowcount:
                    record_order_sales(conn, order["id"], deduct_inventory=True)
                    if not order["shipment_parent"]:
                        conn.execute("DELETE FROM user_carts WHERE user_id = ?", (order["user_id"],))
                    conn.executemany(
                        "INSERT INTO order_confirmation_emails (order_id, audience) VALUES (?, ?)",
                        ((order["id"], audience) for audience in ("customer", "store")),
                    )
                stored_state = conn.execute(
                    "SELECT payment_state FROM orders WHERE id = ? AND user_id = ?",
                    (order["id"], order["user_id"]),
                ).fetchone()["payment_state"]
        finally:
            conn.close()
        return cashfree_status_response(order, stored_state, webhook)
    except RuntimeError as error:
        return jsonify({"error": str(error)}), 503
    except (requests.RequestException, ValueError, InvalidOperation):
        app.logger.exception("Cashfree status verification failed for order %s", merchant_order_id)
        return jsonify({"error": "We could not verify this payment yet. Please try again."}), 502


@app.route("/shop/payment/cashfree/return")
def cashfree_payment_return():
    return render_template("payment_result.html")


# ---------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------
@app.route("/admin/")
def dashboard():
    if "user_id" not in session:
        return render_template("dashboard.html", show_login=True)
    conn = get_connection()
    products = conn.execute("SELECT * FROM products").fetchall()

    total_products = len(products)
    total_stock_units = sum(p["quantity"] for p in products)
    total_stock_value = round(sum(p["quantity"] * p["cost_price"] for p in products), 2)

    sales = conn.execute("SELECT * FROM sales").fetchall()
    total_sales_amount = round(sum(s["quantity"] * s["selling_price"] for s in sales), 2)

    low_stock_products = [p for p in products if p["quantity"] <= p["reorder_level"]]

    recent_sales_rows = conn.execute(
        """
        SELECT sales.*, COALESCE(sales.product_name, products.name) AS display_product_name
        FROM sales
        LEFT JOIN products ON sales.product_id = products.id
        ORDER BY sales.date DESC
        LIMIT 5
        """
    ).fetchall()
    conn.close()

    recent_sales = [
        {
            "date": parse_date(s["date"]),
            "product_name": s["display_product_name"] or "—",
            "quantity": s["quantity"],
            "total_amount": round(s["quantity"] * s["selling_price"], 2),
            "customer": s["customer"],
        }
        for s in recent_sales_rows
    ]

    return render_template(
        "dashboard.html",
        total_products=total_products,
        total_stock_units=total_stock_units,
        total_stock_value=total_stock_value,
        total_sales_amount=total_sales_amount,
        low_stock_products=low_stock_products,
        recent_sales=recent_sales,
    )


# ---------------------------------------------------------------
# PRODUCTS
# ---------------------------------------------------------------
ADMIN_PRODUCT_SIZES = ("XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL")


@app.route("/admin/products")
def products():
    if "user_id" not in session:
        return render_template("products.html", show_login=True)
    conn = get_connection()
    all_products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
    conn.close()
    groups = {}
    for product in all_products:
        key = (product["name"], product["color"] or "")
        groups.setdefault(key, []).append(product)
    return render_template("products.html", products=all_products, product_groups=list(groups.values()))


@app.route("/admin/products/add", methods=["GET", "POST"])
def add_product():
    if "user_id" not in session:
        if request.method == "POST":
            return redirect(url_for("shop"))
        return render_template("add_product.html", show_login=True)
    if request.method == "POST":
        conn = get_connection()
        try:
            image_url = request.form.get("image_url", "").strip()
            if "product_image" in request.files:
                file = request.files["product_image"]
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    unique_name = f"{now_iso().replace(':', '').replace('.', '')}_{filename}"
                    file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                    image_url = f"/uploads/{unique_name}"

            selling_price, discounted_price = parse_product_prices(request.form)

            sizes = request.form.getlist("size") or ["M"]
            for size in sizes:
                sku = request.form["sku"].strip()
                if len(sizes) > 1:
                    sku = f"{sku}-{size.lower().replace(' ', '-')}"
                conn.execute(
                    """
                    INSERT INTO products
                        (name, sku, category, size, color, image_url, cost_price, selling_price,
                         discounted_price, quantity, reorder_level, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        request.form["name"].strip(), sku,
                        request.form.get("category", "").strip(), size,
                        request.form.get("color", "").strip(), image_url,
                        float(request.form["cost_price"]), selling_price,
                        discounted_price, int(request.form.get("quantity", 0)),
                        int(request.form.get("reorder_level", 5)), now_iso(),
                    ),
                )
            conn.commit()
            flash(f'Product "{request.form["name"]}" added.', "success")
            conn.close()
            return redirect(url_for("products"))
        except (sqlite3.IntegrityError, ValueError, KeyError) as e:
            flash(f"Error adding product: {e}", "error")
            conn.close()

    return render_template("add_product.html", sizes=ADMIN_PRODUCT_SIZES)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
def edit_product(product_id):
    if "user_id" not in session:
        if request.method == "POST":
            return redirect(url_for("shop"))
        conn = get_connection()
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        conn.close()
        if product is None:
            return redirect(url_for("products"))
        return render_template("edit_product.html", product=product, show_login=True)
    conn = get_connection()
    if request.method == "POST":
        conn.execute("BEGIN IMMEDIATE")
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()

    if product is None:
        conn.close()
        flash("Product not found.", "error")
        return redirect(url_for("products"))
    variants = conn.execute(
        "SELECT * FROM products WHERE name = ? AND COALESCE(color, '') = COALESCE(?, '') ORDER BY id",
        (product["name"], product["color"]),
    ).fetchall()
    remaining_variants = list(variants)
    size_rows = []
    missing_sizes = []
    for size in ADMIN_PRODUCT_SIZES:
        variant = next((row for row in remaining_variants if row["size"] == size), None)
        if variant is None and size == "XXL":
            variant = next((row for row in remaining_variants if row["size"] == "2XL"), None)
        if variant is None:
            missing_sizes.append(size)
            size_rows.append((size, f"new_quantity_{size}", 0))
        else:
            remaining_variants.remove(variant)
            size_rows.append((size, f"quantity_{variant['id']}", variant["quantity"]))
    size_rows.extend(
        (row["size"] or "Free Size", f"quantity_{row['id']}", row["quantity"])
        for row in remaining_variants
    )

    if request.method == "POST":
        try:
            image_url = request.form.get("image_url", "").strip()
            if "product_image" in request.files:
                file = request.files["product_image"]
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    unique_name = f"{now_iso().replace(':', '').replace('.', '')}_{filename}"
                    file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                    image_url = f"/uploads/{unique_name}"

            selling_price, discounted_price = parse_product_prices(request.form)
            for variant in variants:
                quantity = int(request.form.get(f"quantity_{variant['id']}", variant["quantity"]))
                if quantity < 0:
                    raise ValueError("Stock quantities must be zero or greater.")
                conn.execute(
                    """
                    UPDATE products
                    SET name = ?, category = ?, color = ?, image_url = ?, cost_price = ?,
                        selling_price = ?, discounted_price = ?, quantity = ?, reorder_level = ?
                    WHERE id = ?
                    """,
                    (
                        request.form["name"].strip(),
                        request.form.get("category", "").strip(),
                        request.form.get("color", "").strip(),
                        image_url,
                        float(request.form["cost_price"]),
                        selling_price,
                        discounted_price,
                        quantity,
                        int(request.form.get("reorder_level", 5)),
                        variant["id"],
                    ),
                )
            for size in missing_sizes:
                quantity = int(request.form.get(f"new_quantity_{size}", "") or 0)
                if quantity < 0:
                    raise ValueError("Stock quantities must be zero or greater.")
                if quantity:
                    sku = f"{product['sku']}-{size.lower()}-{uuid.uuid4().hex}"
                    conn.execute(
                        """
                        INSERT INTO products
                            (name, sku, category, size, color, image_url, cost_price,
                             selling_price, discounted_price, quantity, reorder_level, created_at,
                             is_archived)
                        SELECT name, ?, category, ?, color, image_url, cost_price,
                               selling_price, discounted_price, ?, reorder_level, ?, is_archived
                        FROM products WHERE id = ?
                        """,
                        (sku, size, quantity, now_iso(), product_id),
                    )
            conn.commit()
            flash(f'Product "{request.form["name"]}" updated.', "success")
            conn.close()
            return redirect(url_for("products"))
        except (sqlite3.IntegrityError, ValueError, KeyError) as e:
            flash(f"Error updating product: {e}", "error")
            conn.close()
    else:
        conn.close()

    return render_template("edit_product.html", product=product, size_rows=size_rows)


@app.route("/admin/products/<int:product_id>/delete", methods=["POST"])
def delete_product(product_id):
    if "user_id" not in session:
        return redirect(url_for("shop"))
    conn = get_connection()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()
    if product:
        flash(f'Product "{product["name"]}" deleted.', "success")
    return redirect(url_for("products"))


# ---------------------------------------------------------------
# PURCHASES (stock coming IN)
# ---------------------------------------------------------------
@app.route("/admin/purchases")
def purchases():
    if "user_id" not in session:
        return render_template("purchases.html", show_login=True)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT purchases.*, products.name AS product_name
        FROM purchases
        LEFT JOIN products ON purchases.product_id = products.id
        ORDER BY purchases.date DESC
        """
    ).fetchall()
    conn.close()

    all_purchases = [
        {
            "date": parse_date(r["date"]),
            "product_name": r["product_name"] or "—",
            "quantity": r["quantity"],
            "cost_price": r["cost_price"],
            "total_cost": round(r["quantity"] * r["cost_price"], 2),
            "supplier": r["supplier"],
        }
        for r in rows
    ]
    return render_template("purchases.html", purchases=all_purchases)


@app.route("/admin/purchases/add", methods=["GET", "POST"])
def add_purchase():
    if "user_id" not in session:
        if request.method == "POST":
            return redirect(url_for("shop"))
        conn = get_connection()
        all_products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
        conn.close()
        return render_template("add_purchase.html", products=all_products, show_login=True)
    conn = get_connection()
    all_products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()

    if request.method == "POST":
        try:
            product_id = int(request.form["product_id"])
            quantity = int(request.form["quantity"])
            cost_price = float(request.form["cost_price"])
            supplier = request.form.get("supplier", "").strip()

            product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                flash("Product not found.", "error")
            else:
                conn.execute(
                    "INSERT INTO purchases (product_id, quantity, cost_price, supplier, date) VALUES (?, ?, ?, ?, ?)",
                    (product_id, quantity, cost_price, supplier, now_iso()),
                )
                conn.execute(
                    "UPDATE products SET quantity = quantity + ?, cost_price = ? WHERE id = ?",
                    (quantity, cost_price, product_id),
                )
                conn.commit()
                flash(f'Purchase recorded: {quantity} x {product["name"]}.', "success")
                conn.close()
                return redirect(url_for("purchases"))
        except (sqlite3.IntegrityError, ValueError, KeyError) as e:
            flash(f"Error recording purchase: {e}", "error")

    conn.close()
    return render_template("add_purchase.html", products=all_products)


# ---------------------------------------------------------------
# SALES (stock going OUT)
# ---------------------------------------------------------------
FULFILLMENT_STATUSES = ("Ordered", "Dispatched", "Shipped", "Delivered")


@app.route("/admin/sales")
def sales():
    if "user_id" not in session:
        return render_template("sales.html", show_login=True)
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT sales.*, COALESCE(sales.product_name, products.name) AS display_product_name,
               orders.order_number, orders.shipping_address_json, orders.items AS order_items,
               orders.fulfillment_status, orders.tracking_details, orders.shipment_parent,
               feedback.reason, feedback.hesitation, addon.order_number AS addon_number
        FROM sales
        LEFT JOIN products ON sales.product_id = products.id
        LEFT JOIN orders ON sales.order_id = orders.id
        LEFT JOIN order_feedback feedback ON feedback.order_id = orders.id
        LEFT JOIN orders addon ON addon.shipment_parent = orders.order_number AND addon.payment_state='COMPLETED'
        ORDER BY sales.date DESC
        """
    ).fetchall()
    conn.close()

    all_sales = []
    for r in rows:
        item = {}
        address = {}
        try:
            items = json.loads(r["order_items"] or "[]")
            index = r["order_item_index"]
            if isinstance(items, list) and isinstance(index, int) and 0 <= index < len(items):
                if isinstance(items[index], dict):
                    item = items[index]
        except (TypeError, ValueError):
            pass
        try:
            saved_address = json.loads(r["shipping_address_json"] or "{}")
            if isinstance(saved_address, dict):
                address = saved_address
        except (TypeError, ValueError):
            pass
        all_sales.append({
            "date": parse_date(r["date"]),
            "product_name": item.get("name") or r["display_product_name"] or "—",
            "sku": item.get("sku"),
            "size": item.get("size"),
            "color": item.get("color"),
            "quantity": r["quantity"],
            "selling_price": r["selling_price"],
            "total_amount": round(r["quantity"] * r["selling_price"], 2),
            "customer": address.get("name") or r["customer"],
            "order_number": r["order_number"],
            "ship_with": r["shipment_parent"] or r["addon_number"],
            "reason": r["reason"], "hesitation": r["hesitation"],
            "order_id": r["order_id"] if r["order_number"] else None,
            "fulfillment_status": r["fulfillment_status"],
            "tracking_details": r["tracking_details"],
            "address": address,
        })
    return render_template("sales.html", sales=all_sales, statuses=FULFILLMENT_STATUSES)


@app.post("/admin/sales/orders/<int:order_id>/fulfillment")
def update_sale_fulfillment(order_id):
    fulfillment_status = request.form.get("fulfillment_status")
    tracking_details = request.form.get("tracking_details", "").strip()
    if fulfillment_status not in FULFILLMENT_STATUSES or len(tracking_details) > 500:
        flash("Choose a valid status and keep tracking details within 500 characters.", "error")
        return redirect(url_for("sales"), code=303)
    conn = get_connection()
    email_pending = False
    try:
        pending = conn.execute("""SELECT child.order_number FROM orders child JOIN orders parent
            ON parent.order_number=child.shipment_parent WHERE parent.id=? AND child.payment_state='PENDING'""",
            (order_id,)).fetchone()
        if pending:
            verify_cashfree_order(pending["order_number"])
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            parent = conn.execute("SELECT COALESCE(shipment_parent, order_number) FROM orders WHERE id=? AND payment_state='COMPLETED'",
                                  (order_id,)).fetchone()
            if not parent:
                abort(404)
            if conn.execute("SELECT 1 FROM orders WHERE shipment_parent=? AND payment_state='PENDING'",
                            (parent[0],)).fetchone():
                flash("An add-on payment is pending. Wait for payment confirmation before dispatch.", "info")
                return redirect(url_for("sales"), code=303)
            updated = conn.execute(
                """UPDATE orders SET fulfillment_status = ?, tracking_details = ?
                   WHERE (order_number = ? OR shipment_parent = ?) AND payment_state = 'COMPLETED'""",
                (fulfillment_status, tracking_details, parent[0], parent[0]),
            )
            if not updated.rowcount:
                abort(404)
            if fulfillment_status == "Shipped" and tracking_details:
                conn.execute(
                    """INSERT INTO order_shipping_emails (order_id, tracking_details) VALUES (?, ?)
                       ON CONFLICT(order_id, tracking_details) DO NOTHING""",
                    (order_id, tracking_details),
                )
                email_pending = conn.execute(
                    """SELECT sent_at IS NULL FROM order_shipping_emails
                       WHERE order_id = ? AND tracking_details = ?""",
                    (order_id, tracking_details),
                ).fetchone()[0]
    finally:
        conn.close()
    flash("Order status and tracking saved.", "success")
    if email_pending:
        try:
            email_sent = send_order_shipping_email(order_id, tracking_details)
        except sqlite3.Error:
            app.logger.exception("Could not record shipping email delivery for order %s", order_id)
            email_sent = False
        if email_sent:
            flash("Tracking email accepted by the mail server.", "success")
        else:
            flash("Email delivery could not be confirmed. The shipment update was saved.", "info")
    return redirect(url_for("sales"), code=303)


@app.route("/admin/subscribers")
def subscribers():
    if "user_id" not in session:
        return render_template("subscribers.html", subscribers=[], show_login=True)
    conn = get_connection()
    rows = conn.execute(
        "SELECT email, subscribed_at FROM subscribers ORDER BY subscribed_at DESC"
    ).fetchall()
    conn.close()
    return render_template("subscribers.html", subscribers=rows)


@app.route("/admin/subscribers/delete", methods=["POST"])
def delete_subscriber():
    if "user_id" not in session:
        return redirect(url_for("subscribers"))
    email = (request.form.get("email") or "").strip().lower()
    conn = get_connection()
    conn.execute("DELETE FROM subscribers WHERE email = ?", (email,))
    conn.commit()
    conn.close()
    flash("Subscriber removed.", "success")
    return redirect(url_for("subscribers"))


@app.route("/admin/sales/add", methods=["GET", "POST"])
def add_sale():
    if "user_id" not in session:
        if request.method == "POST":
            return redirect(url_for("shop"))
        conn = get_connection()
        all_products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
        conn.close()
        return render_template("add_sale.html", products=all_products, show_login=True)
    conn = get_connection()
    all_products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()

    if request.method == "POST":
        try:
            product_id = int(request.form["product_id"])
            quantity = int(request.form["quantity"])
            selling_price = float(request.form["selling_price"])
            customer = request.form.get("customer", "").strip()

            product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()

            if product is None:
                flash("Product not found.", "error")
            elif quantity > product["quantity"]:
                flash(
                    f'Not enough stock for {product["name"]}. Only {product["quantity"]} left.',
                    "error",
                )
            else:
                conn.execute(
                    "INSERT INTO sales (product_id, quantity, selling_price, customer, date) VALUES (?, ?, ?, ?, ?)",
                    (product_id, quantity, selling_price, customer, now_iso()),
                )
                conn.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE id = ?",
                    (quantity, product_id),
                )
                conn.commit()
                flash(f'Sale recorded: {quantity} x {product["name"]}.', "success")
                conn.close()
                return redirect(url_for("sales"))
        except (sqlite3.IntegrityError, ValueError, KeyError) as e:
            flash(f"Error recording sale: {e}", "error")

    conn.close()
    return render_template("add_sale.html", products=all_products)


@app.route("/shop/shipping")
def shipping():
    html_path = os.path.join(app.static_folder, "storefront", "shipping.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return inject_google_client_id(f.read())


@app.route("/shop/checkout")
def checkout():
    return render_template("checkout.html", first_order_discount_enabled=first_order_discount_enabled())


@app.route("/shop/our-story")
def thugil_story():
    return render_template("thugil_story_page.html")


@app.route("/shop/shipping-returns")
def shipping_returns():
    return render_template("shipping_returns.html")


@app.route("/shop/terms")
def terms():
    return render_template("terms.html")


@app.route("/shop/privacy-policy")
def privacy_policy():
    return render_template("privacy_policy.html")


@app.route("/shop/orders")
def orders():
    return redirect(url_for("shipping"))


@app.route("/api/orders")
def api_orders():
    if "user_id" not in session:
        return jsonify({"orders": []})
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return jsonify({"orders": [dict(row) for row in rows]})


@app.route("/shop/collections")
def collections():
    office_wear = request.args.get("category", "").strip().casefold() == "office wear"
    return render_template(
        "collections.html", office_wear=office_wear,
        office_products=catalog_for_collection("Office Wear") if office_wear else (),
    )


if __name__ == "__main__":
    app.run(debug=True)
