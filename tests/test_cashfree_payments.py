import base64
import hmac
import json
import os
import sqlite3
from datetime import datetime
from decimal import Decimal

import pytest

import db
import app as app_module
from app import app
from shipping import shipping_charge


@pytest.mark.parametrize(("month", "code"), tuple(enumerate((
    "PONGJAN10", "THAIFEB10", "PANGMAR10", "PUTHAPR10",
    "CHITMAY10", "VAIKJUN10", "AADIJUL10", "POOJAUG10",
    "NAVASEP10", "DEEPOCT10", "KARTNOV10", "VAIKDEC10",
), start=1)))
def test_monthly_discount_code(month, code, monkeypatch):
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, month, 1, tzinfo=tz)

    monkeypatch.setattr(app_module, "datetime", FixedClock)
    assert app_module.monthly_discount_code() == code


@pytest.mark.parametrize(("pin", "count", "subtotal", "charge"), [
    ("635109", 1, "1499", 57),
    ("635109", 3, "4497", 103),
    ("635302", 2, "2998", 71),
    ("635302", 4, "4000", 137),
    ("623522", 1, "1499", 107),
    ("623522", 2, "2998", 138),
    ("600001", 2, "2998", 138),
    ("641001", 3, "4598.99", 189),
    ("641001", 3, "4599", 0),
    ("500001", 4, "4000", 327),
    ("560001", 1, "1499", 125),
    ("400607", 1, "1499", 125),
    ("400607", 2, "2998", 168),
    ("682001", 5, "4000", 398),
    ("682001", 9, "4000", 714),
    ("682001", 11, "4000", 820),
    ("744101", 1, "1499", 135),
])
def test_shipping_rates(pin, count, subtotal, charge):
    assert shipping_charge(pin, count, Decimal(subtotal)) == charge


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise app_module.requests.HTTPError(response=self)

    def json(self):
        return self.payload


@pytest.fixture
def cashfree_client(tmp_path, monkeypatch):
    database_path = tmp_path / "cashfree-test.db"
    monkeypatch.setattr(db, "DB_PATH", str(database_path))
    db.init_db()

    conn = db.get_connection()
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        ("Test Customer", "payment-test@example.com", "", "2026-01-01T00:00:00"),
    )
    user_id = cursor.lastrowid
    conn.execute(
        """
        INSERT INTO user_addresses
            (user_id, name, email, phone, address, address_line_2, city, pincode, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            "Test Customer",
            "payment-test@example.com",
            "9876543210",
            "1 Test Street",
            "",
            "Chennai",
            "600001",
            "2026-01-01T00:00:00",
        ),
    )
    product_id = conn.execute(
        """
        INSERT INTO products (name, sku, size, selling_price, discounted_price, quantity, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("Test Kurta", "payment-test-kurta", "M", 100, 75, 2, "2026-01-01T00:00:00"),
    ).lastrowid
    conn.commit()
    conn.close()

    monkeypatch.setenv("CASHFREE_APP_ID", "test-app")
    monkeypatch.setenv("CASHFREE_SECRET_KEY", "test-secret")
    monkeypatch.setenv("CASHFREE_ENV", "sandbox")
    monkeypatch.setenv("FIRST_ORDER_DISCOUNT_ENABLED", "true")
    monkeypatch.setenv("CASHFREE_REDIRECT_BASE_URL", "https://shop.example")
    monkeypatch.setattr(app_module, "send_storefront_email", lambda message, **kwargs: None)

    client = app.test_client()
    client.product_id = product_id
    with client.session_transaction() as session:
        session["user_id"] = user_id
    return client, database_path


@pytest.mark.parametrize("quantity,rate", [(1,0),(2,0),(3,10),(4,15),(5,15),(6,20),(9,20),(10,20),(11,0)])
def test_automatic_pack_totals(cashfree_client, quantity, rate):
    client, path = cashfree_client
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE products SET quantity=12")
    items = [{"product_id": client.product_id, "qty": quantity}]
    body = dict(address_id=1, items=items, include_delivery=True)
    quote = client.post("/api/store/checkout/quote", json=body).json
    estimate = client.post("/api/store/delivery", json=dict(items=items, pincode="600001")).json
    assert quote["pack_rate"] == rate
    assert quote["discount"] == quantity * 75 * rate / 100
    assert quote["total"] == quantity * 75 - quote["discount"] + estimate["shipping"]
    assert quote["shipping"] == shipping_charge("600001", quantity, Decimal("0"))
    assert quote["delivery"] == estimate["delivery"]


def test_paid_pack_feedback_and_shipment(cashfree_client, monkeypatch):
    client, path = cashfree_client
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE products SET quantity=5")
        extra = conn.execute("""INSERT INTO products (name,sku,size,selling_price,quantity,created_at)
                                VALUES ('Matching dress','extra','M',120,3,'2026-01-01')""").lastrowid
    charges = {}

    def create(url, **kwargs):
        body = kwargs["json"]
        charges[body["order_id"]] = body["order_amount"]
        return FakeResponse(dict(order_id=body["order_id"],payment_session_id="session"))

    def paid(url, **kwargs):
        number = url.split("/")[-1]
        return FakeResponse(dict(order_id=number,order_amount=charges[number],order_status="PAID",order_currency="INR"))

    monkeypatch.setattr(app_module.requests, "post", create)
    monkeypatch.setattr(app_module.requests, "get", paid)
    endpoint = "/api/payments/cashfree"
    items = [dict(product_id=client.product_id,qty=2),dict(product_id=extra,qty=1)]
    parent = client.post(endpoint, json=dict(address_id=1,items=items)).json["merchant_order_id"]
    assert charges[parent] == 243 + 189
    followup = "/api/store/thank-you/" + parent
    assert client.get(followup).status_code == 404
    assert client.post(followup, json=dict(reason="test")).status_code == 404
    with sqlite3.connect(path) as conn:
        addon = conn.execute("""INSERT INTO products (name,sku,size,selling_price,quantity,created_at)
                                VALUES ('Another dress','third','L',110,1,'2026-01-01')""").lastrowid
    assert client.get(f"{endpoint}/{parent}/status").json["state"] == "COMPLETED"
    assert client.get(followup).json["offer"]["variants"][0]["id"] == addon
    with sqlite3.connect(path) as conn:
        paid_at = conn.execute("SELECT paid_at FROM orders").fetchone()[0]
        conn.execute("UPDATE orders SET paid_at='2000-01-01T00:00:00'")
    assert client.get(followup).json["offer"] is None
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE orders SET paid_at=?, fulfillment_status='Shipped'", (paid_at,))
    assert client.get(followup).json["offer"] is None
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE orders SET fulfillment_status='Ordered'")
    other = app.test_client()
    with other.session_transaction() as session:
        session["user_id"] = 900
    assert other.get(followup).status_code == 404
    assert client.post(followup, json=dict(reason="Fit",hesitation="Price")).status_code == 200
    assert not client.get(followup).json["survey"]
    payload = dict(shipment_parent=parent,items=[dict(product_id=addon,qty=1)],quoted_total=110)
    assert other.post(endpoint,json=payload).status_code == 400
    assert client.post(endpoint,json={**payload,"items":[dict(product_id=extra,qty=1)],"quoted_total":120}).status_code == 400
    assert client.post(endpoint,json={**payload,"quoted_total":1}).status_code == 400
    child = client.post(endpoint,json=payload).json["merchant_order_id"]
    assert charges[child] == 110
    assert client.post(endpoint,json=payload).status_code == 400
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE users SET is_admin=1")
    with monkeypatch.context() as patch:
        patch.setattr(app_module.requests, "get", lambda *a,**kw: FakeResponse(dict(order_id=child,order_status="ACTIVE")))
        client.post("/admin/sales/orders/1/fulfillment", data={"fulfillment_status":"Dispatched"})
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT fulfillment_status FROM orders WHERE id=1").fetchone()[0] == "Ordered"
    assert client.post("/api/user/cart",json={"cart":[dict(product_id=extra,qty=1)]}).status_code == 200
    assert client.get(f"{endpoint}/{child}/status").json["state"] == "COMPLETED"
    assert client.get(followup).json["offer"] is None
    assert client.get("/api/store/thank-you/"+child).json["parent"] == parent
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT reason,hesitation FROM order_feedback").fetchone()==("Fit","Price")
        assert conn.execute("SELECT quantity FROM products WHERE id=?", (addon,)).fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM sales").fetchone()[0] == 3
        assert conn.execute("SELECT count(*) FROM user_carts").fetchone()[0] == 1
        assert conn.execute("SELECT count(DISTINCT shipping_address_json) FROM orders").fetchone()[0] == 1
    assert b"Ship with" in client.get("/admin/sales").data
    assert client.post("/admin/sales/orders/1/fulfillment",data={"fulfillment_status":"Dispatched"}).status_code == 303
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM orders WHERE fulfillment_status='Dispatched'").fetchone()[0] == 2


def test_cashfree_checkout_uses_server_prices_and_confirms_only_verified_payment(
    cashfree_client, monkeypatch
):
    client, database_path = cashfree_client
    payment_request = {}

    def fake_post(url, **kwargs):
        payment_request["url"] = url
        payment_request.update(kwargs["json"])
        payment_request["headers"] = kwargs["headers"]
        return FakeResponse({
            "order_id": kwargs["json"]["order_id"],
            "order_status": "ACTIVE",
            "payment_session_id": "cashfree-session-123",
        })

    monkeypatch.setattr("app.requests.post", fake_post)
    items = [{"product_id": client.product_id, "qty": 1, "price": 1}]
    quote = client.post("/api/store/checkout/quote", json={"address_id": 1, "items": items})
    assert quote.json == {"merchandise": 75, "shipping": 107, "total": 182}
    stale = client.post("/api/payments/cashfree", json={
        "address_id": 1, "items": items, "quoted_total": 75,
    })
    assert stale.status_code == 400
    assert not payment_request
    response = client.post(
        "/api/payments/cashfree",
        json={
            "address_id": 1,
            "total": 1,
            "items": items,
            "quoted_total": quote.json["total"],
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert payment_request["url"] == "https://sandbox.cashfree.com/pg/orders"
    assert payment_request["order_amount"] == 182
    assert payment_request["order_currency"] == "INR"
    assert payment_request["customer_details"]["customer_phone"] == "9876543210"
    assert payment_request["order_meta"]["return_url"].startswith(
        "https://shop.example/shop/payment/cashfree/return?order_id="
    )
    assert payment_request["order_meta"]["notify_url"] == "https://shop.example/api/payments/cashfree/webhook"
    assert payment_request["headers"]["x-client-id"] == "test-app"
    assert payment_request["headers"]["x-client-secret"] == "test-secret"
    assert data["payment_session_id"] == "cashfree-session-123"

    monkeypatch.setattr(
        "app.requests.get",
        lambda *args, **kwargs: FakeResponse({
            "order_id": data["merchant_order_id"],
            "order_status": "PAID",
            "order_amount": 182,
            "order_currency": "INR",
        }),
    )
    status = client.get(
        f"/api/payments/cashfree/{data['merchant_order_id']}/status"
    )
    assert status.status_code == 200
    assert status.get_json()["state"] == "COMPLETED"

    conn = sqlite3.connect(database_path)
    order = conn.execute(
        "SELECT total_amount, status, payment_state, cashfree_order_id, shipping_charge FROM orders"
    ).fetchone()
    conn.close()
    assert order == (182.0, "confirmed", "COMPLETED", data["merchant_order_id"], 107)
    repeated = client.get(f"/api/payments/cashfree/{data['merchant_order_id']}/status")
    assert repeated.status_code == 200
    conn = sqlite3.connect(database_path)
    assert conn.execute("SELECT quantity, selling_price, product_name FROM sales").fetchall() == [(1, 75, "Test Kurta")]
    conn.close()


def test_paid_webhook_sends_separate_order_emails_and_retries_only_failed_copy(cashfree_client, monkeypatch):
    client, database_path = cashfree_client
    monkeypatch.setattr(app_module.requests, "post", lambda url, **kwargs: FakeResponse({
        "order_id": kwargs["json"]["order_id"], "payment_session_id": "webhook-session",
    }))
    response = client.post("/api/payments/cashfree", json={
        "address_id": 1, "items": [{"product_id": client.product_id, "qty": 1}],
    })
    order_id = response.json["merchant_order_id"]
    monkeypatch.setattr(app_module.requests, "get", lambda *args, **kwargs: FakeResponse({
        "order_id": order_id, "order_status": "PAID", "order_amount": 182, "order_currency": "INR",
    }))
    delivered = []
    attempts = []

    def send(message, **kwargs):
        recipient = str(message["To"])
        attempts.append(recipient)
        if len(attempts) == 1:
            raise OSError("Temporary SMTP failure")
        delivered.append((recipient, message.get_content()))

    monkeypatch.setattr(app_module, "send_storefront_email", send)
    body = json.dumps({"type": "PAYMENT_SUCCESS_WEBHOOK", "data": {"order": {"order_id": order_id}}})
    timestamp = "1795622400000"
    signature = base64.b64encode(hmac.digest(b"test-secret", (timestamp + body).encode(), "sha256")).decode()
    webhook = app.test_client()
    headers = {"x-webhook-timestamp": timestamp, "x-webhook-signature": signature}
    endpoint = "/api/payments/cashfree/webhook"
    assert webhook.post(endpoint, data=body + " ", content_type="application/json", headers=headers).status_code == 401
    assert webhook.post(endpoint, data=body, content_type="application/json", headers=headers).status_code == 503
    assert webhook.post(endpoint, data=body, content_type="application/json", headers=headers).status_code == 200
    assert webhook.post(endpoint, data=body, content_type="application/json", headers=headers).status_code == 200
    assert attempts == ["payment-test@example.com", "thugile.official@gmail.com", "payment-test@example.com"]
    for _, content in delivered:
        for detail in (order_id, "Test Kurta", "payment-test-kurta", "M", "1 Test Street",
                       "9876543210", "Shipping: ₹107.00", "Total paid: ₹182.00"):
            assert detail in content
    with sqlite3.connect(database_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sales").fetchone() == (1,)
        assert conn.execute("SELECT quantity FROM products WHERE id = ?", (client.product_id,)).fetchone() == (1,)



def test_cashfree_checkout_rejects_client_controlled_stock_and_prices(cashfree_client):
    client, _ = cashfree_client

    response = client.post(
        "/api/payments/cashfree",
        json={
            "address_id": 1,
            "items": [
                {"product_id": client.product_id, "qty": 2, "price": 0.01},
                {"product_id": client.product_id, "qty": 2, "price": 0.01},
            ],
        },
    )

    assert response.status_code == 400
    assert "no longer available" in response.get_json()["error"]


def test_cashfree_status_does_not_confirm_amount_or_currency_mismatch(
    cashfree_client, monkeypatch
):
    client, database_path = cashfree_client
    monkeypatch.setattr(
        "app.requests.post",
        lambda url, **kwargs: FakeResponse({
            "order_id": kwargs["json"]["order_id"],
            "payment_session_id": "cashfree-session-456",
        }),
    )
    created = client.post(
        "/api/payments/cashfree",
        json={"address_id": 1, "items": [{"product_id": client.product_id, "qty": 1}]},
    ).get_json()
    monkeypatch.setattr(
        "app.requests.get",
        lambda *args, **kwargs: FakeResponse({
            "order_id": created["merchant_order_id"],
            "order_status": "PAID",
            "order_amount": 1,
            "order_currency": "USD",
        }),
    )

    response = client.get(
        f"/api/payments/cashfree/{created['merchant_order_id']}/status"
    )

    assert response.status_code == 502
    conn = sqlite3.connect(database_path)
    state = conn.execute("SELECT status, payment_state FROM orders").fetchone()
    conn.close()
    assert state == ("pending", "PENDING")


def test_production_uses_cashfree_production_api(monkeypatch):
    monkeypatch.setenv("CASHFREE_APP_ID", "test-app")
    monkeypatch.setenv("CASHFREE_SECRET_KEY", "test-secret")
    monkeypatch.setenv("CASHFREE_ENV", "production")
    monkeypatch.setenv("CASHFREE_REDIRECT_BASE_URL", "https://shop.example")

    api_base, credentials, environment = app_module.get_cashfree_settings()

    assert api_base == "https://api.cashfree.com/pg"
    assert credentials == {"client_id": "test-app", "client_secret": "test-secret"}
    assert environment == "production"


def test_env_file_loader_supports_quotes_comments_and_existing_environment(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'export CASHFREE_APP_ID = "sandbox-app"\n'
        "CASHFREE_SECRET_KEY=secret#fragment\n"
        "CASHFREE_ENV=production\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CASHFREE_ENV", "sandbox")
    monkeypatch.delenv("CASHFREE_APP_ID", raising=False)
    monkeypatch.delenv("CASHFREE_SECRET_KEY", raising=False)

    app_module.load_env_file(str(env_file))

    assert os.environ["CASHFREE_APP_ID"] == "sandbox-app"
    assert os.environ["CASHFREE_SECRET_KEY"] == "secret#fragment"
    assert os.environ["CASHFREE_ENV"] == "sandbox"


def test_checkout_uses_cashfree_hosted_checkout():
    response = app.test_client().get("/shop/checkout")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="payment"' not in page
    assert "Continue to Pay" in page
    assert "https://sdk.cashfree.com/js/v3/cashfree.js" in page
    assert "phonepe" not in page.lower()


def test_cashfree_checkout_reports_missing_server_credentials(cashfree_client, monkeypatch):
    client, _ = cashfree_client
    monkeypatch.delenv("CASHFREE_SECRET_KEY")

    response = client.post(
        "/api/payments/cashfree",
        json={"address_id": 1, "items": [{"product_id": client.product_id, "qty": 1}]},
    )

    assert response.status_code == 503
    assert "CASHFREE_APP_ID and CASHFREE_SECRET_KEY" in response.get_json()["error"]


def test_cashfree_order_creation_failure_does_not_leave_pending_order(
    cashfree_client, monkeypatch, caplog
):
    client, database_path = cashfree_client
    monkeypatch.setattr(
        "app.requests.post",
        lambda *args, **kwargs: FakeResponse(
            {
                "code": "invalid_request",
                "type": "invalid_request_error",
                "message": "customer_phone must contain 10 digits",
            },
            status_code=400,
        ),
    )

    response = client.post(
        "/api/payments/cashfree",
        json={
            "address_id": 1,
            "items": [{"product_id": client.product_id, "qty": 1}],
        },
    )

    assert response.status_code == 502
    conn = sqlite3.connect(database_path)
    state = conn.execute("SELECT status, payment_state FROM orders").fetchone()
    conn.close()
    assert state == ("payment_failed", "FAILED")
    assert "customer_phone must contain 10 digits" in caplog.text
    assert "invalid_request" in caplog.text


def test_monthly_discount_is_applied_to_payment_and_sale(cashfree_client, monkeypatch):
    client, database_path = cashfree_client
    monkeypatch.setattr(app_module, "monthly_discount_code", lambda: "DEEPOCT10")
    charged = {}
    def fake_post(url, **kwargs):
        charged.update(kwargs["json"])
        return FakeResponse({"order_id": charged["order_id"], "payment_session_id": "discount-session"})
    monkeypatch.setattr(app_module.requests, "post", fake_post)
    payload = {"code": " deepoct10 ", "items": [{"product_id": client.product_id, "qty": 2}]}
    preview = client.post("/api/store/discount/validate", json=payload)
    assert preview.status_code == 200
    assert preview.json["total"] == 135
    assert preview.json["discount"] == 15
    response = client.post("/api/payments/cashfree", json={
        "address_id": 1, "discount_code": "DEEPOCT10", "items": payload["items"], "total": 1,
    })
    assert response.status_code == 200
    assert charged["order_amount"] == 273
    # A pending discounted payment reserves eligibility, including simultaneous retries.
    assert client.post("/api/store/discount/validate", json=payload).status_code == 400
    monkeypatch.setattr(app_module.requests, "get", lambda *args, **kwargs: FakeResponse({
        "order_id": response.json["merchant_order_id"], "order_status": "PAID",
        "order_amount": 273, "order_currency": "INR",
    }))
    assert client.get(f"/api/payments/cashfree/{response.json['merchant_order_id']}/status").status_code == 200
    with sqlite3.connect(database_path) as conn:
        assert conn.execute(
            "SELECT total_amount, discount_code, discount_amount, shipping_charge FROM orders"
        ).fetchone() == (273, "DEEPOCT10", 15, 138)
        assert conn.execute("SELECT quantity, selling_price FROM sales").fetchone() == (2, 67.5)
    assert client.post("/api/store/discount/validate", json=payload).status_code == 400


def test_checkout_quote_applies_free_shipping_threshold_after_discount(cashfree_client, monkeypatch):
    client, database_path = cashfree_client
    monkeypatch.setattr(app_module, "monthly_discount_code", lambda: "DEEPOCT10")
    with sqlite3.connect(database_path) as conn:
        conn.execute("UPDATE products SET discounted_price = 4599 WHERE id = ?", (client.product_id,))
    payload = {"address_id": 1, "items": [{"product_id": client.product_id, "qty": 1}]}
    quote = client.post("/api/store/checkout/quote", json=payload)
    assert quote.json == {"merchandise": 4599, "shipping": 0, "total": 4599}
    quote = client.post("/api/store/checkout/quote", json={**payload, "discount_code": "DEEPOCT10"})
    assert quote.json == {"merchandise": 4139.1, "shipping": 107, "total": 4246.1}
    with sqlite3.connect(database_path) as conn:
        conn.execute("UPDATE user_addresses SET pincode = '000000'")
    assert client.post("/api/store/checkout/quote", json=payload).status_code == 400


def test_discount_rejects_wrong_month_and_existing_customers(cashfree_client, monkeypatch):
    client, database_path = cashfree_client
    monkeypatch.setattr(app_module, "monthly_discount_code", lambda: "DEEPOCT10")
    payload = {"code": "PANGMAR10", "items": [{"product_id": client.product_id, "qty": 1}]}
    assert client.post("/api/store/discount/validate", json=payload).status_code == 400
    payload["code"] = "OCT10"
    assert client.post("/api/store/discount/validate", json=payload).status_code == 400
    with sqlite3.connect(database_path) as conn:
        conn.execute("INSERT INTO orders (user_id, order_number, total_amount, status, payment_state, items, created_at) VALUES (1, 'previous', 75, 'confirmed', 'COMPLETED', '[]', '2026-01-01')")
    payload["code"] = "DEEPOCT10"
    assert client.post("/api/store/discount/validate", json=payload).status_code == 400
    assert client.post("/api/payments/cashfree", json={"address_id": 1, "discount_code": "DEEPOCT10", "items": payload["items"]}).status_code == 400


def test_discount_rounding_matches_paid_total_and_requires_login(cashfree_client, monkeypatch):
    client, database_path = cashfree_client
    monkeypatch.setattr(app_module, "monthly_discount_code", lambda: "DEEPOCT10")
    with sqlite3.connect(database_path) as conn:
        conn.execute("UPDATE products SET discounted_price = 75.05 WHERE id = ?", (client.product_id,))
    payload = {"code": "DEEPOCT10", "items": [{"product_id": client.product_id, "qty": 2}]}
    response = client.post("/api/store/discount/validate", json=payload)
    assert response.json["total"] == 135.09
    with client.session_transaction() as session:
        session.clear()
    assert client.post("/api/store/discount/validate", json=payload).status_code == 401


def test_archived_first_order_offer_is_hidden_and_cannot_be_redeemed(cashfree_client, monkeypatch):
    client, _ = cashfree_client
    monkeypatch.delenv("FIRST_ORDER_DISCOUNT_ENABLED", raising=False)
    code = app_module.monthly_discount_code()
    items = [{"product_id": client.product_id, "qty": 1}]
    assert client.get("/api/store/discount-offer").json == {"code": None, "eligible": False}
    assert 'id="checkout-discount-form"' not in client.get("/shop/checkout").get_data(as_text=True)
    assert client.post("/api/store/discount/validate", json={"code": code, "items": items}).status_code == 400
    assert client.post("/api/payments/cashfree", json={
        "address_id": 1, "items": items, "discount_code": code,
    }).status_code == 400
    assert client.post("/api/store/checkout/quote", json={"address_id": 1, "items": items}).json["total"] == 182
    monkeypatch.setenv("FIRST_ORDER_DISCOUNT_ENABLED", "true")
    assert 'id="checkout-discount-form"' in client.get("/shop/checkout").get_data(as_text=True)


def test_offer_hides_for_any_order_history_and_is_not_cached(cashfree_client):
    client, database_path = cashfree_client
    response = client.get("/api/store/discount-offer")
    assert response.json == {"code": app_module.monthly_discount_code(), "eligible": True}
    assert response.headers["Cache-Control"] == "private, no-store"
    with sqlite3.connect(database_path) as conn:
        conn.execute("INSERT INTO orders (user_id, order_number, total_amount, status, payment_state, items, created_at) VALUES (1, 'past-attempt', 75, 'payment_failed', 'FAILED', '[]', '2026-01-01')")
    response = client.get("/api/store/discount-offer")
    assert response.json == {"code": None, "eligible": False}
    with client.session_transaction() as session:
        session.clear()
    assert client.get("/api/store/discount-offer").json == {"code": None, "eligible": True}
