from email.message import EmailMessage
import ssl
import sqlite3

import pytest

from app import app


def customer():
    client = app.test_client()
    with client.session_transaction() as session:
        session.update(user_id=1, user_name="A customer", user_email="customer@example.com")
    return client


def test_guest_sees_login_and_existing_newsletter():
    response = app.test_client().get("/shop/contact")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'id="contact-form"' not in html
    assert "Login to connect" in html
    assert 'id="google-signin-config"' in html
    assert 'id="newsletter-signup"' in html
    assert 'href="mailto:thugile.official@gmail.com"' in html


def test_customer_starts_with_topics_and_google_name():
    client = customer()
    with client.session_transaction() as session:
        session["google_name"] = "Priya"
    html = client.get("/shop/contact/").get_data(as_text=True)
    assert "Hi Priya, what do you want to know about?" in html
    assert "Login to connect" not in html
    assert html.count('type="radio" name="topic"') == 4
    assert 'id="contact-compose" hidden' in html
    assert 'id="contact-options" hidden' in html


@pytest.fixture
def order_database(monkeypatch):
    monkeypatch.setattr("app.enforce_rate_limit", lambda endpoint: None)
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE orders(user_id INTEGER, order_number TEXT)")
    conn.execute("INSERT INTO orders VALUES(1, 'TT123')")
    conn.execute("INSERT INTO orders VALUES(2, 'TT456')")
    monkeypatch.setattr("app.get_connection", lambda: conn)
    yield conn
    conn.close()


def test_order_requires_ownership_and_message(order_database):
    client = customer()
    payload = {"topic": "Order or delivery", "message": "Where is it?"}
    assert client.post("/api/contact", json=payload).status_code == 400
    payload["order_number"] = "TT456"
    assert client.post("/api/contact", json=payload).status_code == 400
    payload.update(order_number="TT123", message="   ")
    assert client.post("/api/contact", json=payload).status_code == 400


def test_contact_message_is_sent_to_configured_inbox(monkeypatch, order_database):
    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.example.com", 587, 15)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            if exc_type is None:
                raise OSError("Connection closed after accepting the message")
            return False

        def ehlo(self):
            pass

        def starttls(self, context):
            pass

        def login(self, username, password):
            assert (username, password) == ("sender@example.com", "app-password")

        def send_message(self, message):
            sent_messages.append(message)

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    monkeypatch.setenv("CONTACT_EMAIL", "thugile.official@gmail.com")
    monkeypatch.setattr("app.smtplib.SMTP", FakeSMTP)

    response = customer().post(
        "/api/contact",
        json={
            "email": "other@example.com",
            "topic": "Order or delivery",
            "order_number": "TT123",
            "message": "When will it arrive?",
        },
    )

    assert response.status_code == 200
    assert response.get_json()["ok"] is True
    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert isinstance(message, EmailMessage)
    assert message["To"] == "thugile.official@gmail.com"
    assert message["Reply-To"] == "customer@example.com"
    assert "Order: TT123" in message.get_content()
    assert "When will it arrive?" in message.get_content()


def test_contact_message_uses_implicit_tls_on_port_465(monkeypatch):
    sent_messages = []

    class FakeSMTPSSL:
        def __init__(self, host, port, timeout, context):
            assert (host, port, timeout) == ("smtp.gmail.com", 465, 15)
            assert isinstance(context, ssl.SSLContext)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def login(self, username, password):
            assert (username, password) == ("sender@example.com", "app-password")

        def send_message(self, message):
            sent_messages.append(message)

    def unexpected_starttls(*args, **kwargs):
        raise AssertionError("port 465 must use implicit TLS, not STARTTLS")

    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    monkeypatch.setattr("app.smtplib.SMTP_SSL", FakeSMTPSSL)
    monkeypatch.setattr("app.smtplib.SMTP", unexpected_starttls)

    response = customer().post("/api/contact", json={
        "topic": "Product and sizing", "detail": "Size and fit", "message": "Which size?"
    })
    assert response.status_code == 200
    assert len(sent_messages) == 1


def test_contact_rejects_invalid_topic():
    assert customer().post("/api/contact", json={"topic": "Unknown"}).status_code == 400


def test_contact_requires_login():
    response = app.test_client().post("/api/contact", json={"topic": "Something else"})
    assert response.status_code == 401


def test_contact_message_reports_missing_smtp_credentials(monkeypatch):
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)

    response = customer().post("/api/contact", json={"topic": "Something else", "message": "Hi"})

    assert response.status_code == 503
    assert "temporarily unavailable" in response.get_json()["error"]
