import sqlite3
import re
import time

import db
import pytest
from app import app, synchronize_admin_accounts, PRIMARY_ADMIN, ADMIN_RECOVERY, get_google_client_id


@pytest.fixture
def primary_client(admin_auth_client):
    client, _, admin_id = admin_auth_client
    conn = db.get_connection()
    conn.execute("UPDATE users SET email = ?, google_id = 'google-owner' WHERE id = ?", (PRIMARY_ADMIN, admin_id))
    conn.commit()
    conn.close()
    return client


def test_admin_password_setup_then_offline_login(primary_client, monkeypatch):
    client = primary_client
    password = "test-only long password"
    form = dict(action="setup", password=password, confirm=password)
    assert client.post("/admin/login", data=form).status_code == 403
    page = client.get("/admin/login").get_data(as_text=True)
    assert ADMIN_RECOVERY not in page and PRIMARY_ADMIN not in page and "accounts.google.com" not in page
    assert 'name="csrf_token"' in page

    class GoogleResponse:
        status_code = 200

        def json(self):
            return dict(sub="google-owner", email=PRIMARY_ADMIN, email_verified="true",
                        iat=int(time.time()), aud=get_google_client_id())

    monkeypatch.setattr("requests.get", lambda *args, **kwargs: GoogleResponse())
    assert client.post("/api/auth/google", json={"credential": "test"}).status_code == 200
    assert b"Set your admin password" in client.get("/admin/login").data
    assert client.post("/admin/login", data=form).status_code == 302
    assert client.post("/admin/login", data=form).status_code == 403
    client.post("/api/auth/logout")
    monkeypatch.setattr("requests.get", lambda *a, **kw: pytest.fail("External request"))
    assert client.post("/admin/login", data=dict(email=PRIMARY_ADMIN, password="wrong")).status_code == 401
    assert client.post("/admin/login", data=dict(email=ADMIN_RECOVERY, password=password)).status_code == 401
    assert client.post("/admin/login", data=dict(email=PRIMARY_ADMIN, password=password)).status_code == 302
    assert client.get("/admin/products").status_code == 200


def test_recovery_only_resets_primary_admin(primary_client, monkeypatch):
    messages = []
    monkeypatch.setattr("app.send_storefront_email", messages.append)
    client = primary_client
    for email in ("customer@example.com", ADMIN_RECOVERY, PRIMARY_ADMIN):
        client.post("/admin/login", data=dict(action="recover", email=email, recipient="wrong@example.com"))
    assert len(messages) == 1 and messages[0]["To"] == ADMIN_RECOVERY
    token = re.search(r"token=([\w-]+)", messages[0].get_content()).group(1)
    payload = dict(token=token, password="another long test password")
    assert client.post("/api/auth/reset-password", json=payload).status_code == 200
    assert client.post("/api/auth/reset-password", json=payload).status_code == 400
    assert client.post("/admin/login", data=dict(email=PRIMARY_ADMIN, password=payload["password"])).status_code == 302
    assert client.get("/admin/products").status_code == 200


@pytest.fixture
def admin_auth_client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "admin-auth-test.db"))
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    db.init_db()
    conn = db.get_connection()
    customer_id = conn.execute(
        """
        INSERT INTO users (name, email, password_hash, created_at)
        VALUES (?, ?, ?, ?)
        """,
        ("Customer", "customer@example.com", "", "2026-01-01T00:00:00"),
    ).lastrowid
    admin_id = conn.execute(
        """
        INSERT INTO users (name, email, password_hash, created_at, is_admin)
        VALUES (?, ?, ?, ?, 1)
        """,
        ("Admin", "admin@example.com", "", "2026-01-01T00:00:00"),
    ).lastrowid
    conn.execute(
        "INSERT INTO subscribers (email, subscribed_at) VALUES (?, ?)",
        ("subscriber@example.com", "2026-01-01T00:00:00"),
    )
    conn.commit()
    conn.close()
    return app.test_client(), customer_id, admin_id


def login_as(client, user_id):
    with client.session_transaction() as user_session:
        user_session["user_id"] = user_id


def test_every_admin_route_rejects_an_authenticated_customer(admin_auth_client):
    client, customer_id, _ = admin_auth_client
    login_as(client, customer_id)
    routes = (
        ("GET", "/admin/"),
        ("GET", "/admin/products"),
        ("GET", "/admin/products/add"),
        ("POST", "/admin/products/add"),
        ("GET", "/admin/products/1/edit"),
        ("POST", "/admin/products/1/edit"),
        ("POST", "/admin/products/1/delete"),
        ("GET", "/admin/purchases"),
        ("GET", "/admin/purchases/add"),
        ("POST", "/admin/purchases/add"),
        ("GET", "/admin/sales"),
        ("GET", "/admin/subscribers"),
        ("POST", "/admin/subscribers/delete"),
        ("GET", "/admin/sales/add"),
        ("POST", "/admin/sales/add"),
    )

    for method, path in routes:
        response = client.open(path, method=method)
        assert response.status_code == 403, f"{method} {path}"


def test_admin_role_can_access_admin_pages_and_subscriber_list(admin_auth_client):
    client, _, admin_id = admin_auth_client
    login_as(client, admin_id)

    assert client.get("/admin/products").status_code == 200
    add_product_page = client.get("/admin/products/add")
    csrf_token = add_product_page.headers["X-CSRF-Token"]
    assert f'name="csrf_token" value="{csrf_token}"' in add_product_page.get_data(as_text=True)
    response = client.get("/api/newsletter/subscribers")
    assert response.status_code == 200
    assert response.get_json() == {
        "subscribers": [
            {
                "email": "subscriber@example.com",
                "subscribed_at": "2026-01-01T00:00:00",
            }
        ]
    }


def test_admin_can_stock_missing_product_sizes(admin_auth_client):
    client, _, admin_id = admin_auth_client
    login_as(client, admin_id)
    with db.get_connection() as conn:
        product_id = conn.execute(
            """
            INSERT INTO products (name, sku, size, quantity, created_at)
            VALUES ('Kurti', 'KURTI-2XL', '2XL', 3, '2026-01-01')
            """
        ).lastrowid
    path = f"/admin/products/{product_id}/edit"

    page = client.get(path).get_data(as_text=True)
    fields = [
        "new_quantity_XS", "new_quantity_S", "new_quantity_M",
        "new_quantity_L", "new_quantity_XL", f"quantity_{product_id}",
        "new_quantity_3XL", "new_quantity_4XL", "new_quantity_5XL",
    ]
    positions = [page.index(f'name="{field}"') for field in fields]
    assert positions == sorted(positions)
    assert f'name="quantity_{product_id}" value="3"' in page
    assert 'name="new_quantity_XS" value="0"' in page

    data = {
        "name": "Cotton Kurti", "sku": "KURTI-2XL", "color": "Blue",
        "cost_price": "100", "selling_price": "200", "discounted_price": "175",
        f"quantity_{product_id}": "4", "new_quantity_XS": "0", "new_quantity_5XL": "7",
    }
    assert client.post(path, data=data).status_code == 302

    with db.get_connection() as conn:
        rows = conn.execute(
            "SELECT size, quantity, name, color, discounted_price FROM products ORDER BY id"
        ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("2XL", 4, "Cotton Kurti", "Blue", 175),
        ("5XL", 7, "Cotton Kurti", "Blue", 175),
    ]


def test_newsletter_subscriber_list_rejects_customers_and_guests(admin_auth_client):
    client, customer_id, _ = admin_auth_client
    login_as(client, customer_id)
    customer_response = client.get("/api/newsletter/subscribers")
    assert customer_response.status_code == 403

    with client.session_transaction() as user_session:
        user_session.clear()
    guest_response = client.get("/api/newsletter/subscribers")
    assert guest_response.status_code == 401


def test_newly_registered_customer_does_not_get_admin_access(
    admin_auth_client, monkeypatch
):
    client, _, _ = admin_auth_client
    response = client.post(
        "/api/auth/register",
        json={
            "name": "New customer",
            "email": "new-customer@example.com",
            "password": "customer-password",
        },
    )

    assert response.status_code == 200
    assert client.get("/admin/").status_code == 403


def test_admin_roles_are_synchronized_from_configured_email_allowlist(
    admin_auth_client, monkeypatch
):
    _, _, admin_id = admin_auth_client
    monkeypatch.setenv("ADMIN_EMAILS", " ADMIN@example.com ")

    synchronize_admin_accounts()

    conn = db.get_connection()
    admin_role = conn.execute(
        "SELECT is_admin FROM users WHERE id = ?", (admin_id,)
    ).fetchone()["is_admin"]
    customer_role = conn.execute(
        "SELECT is_admin FROM users WHERE email = ?",
        ("customer@example.com",),
    ).fetchone()["is_admin"]
    conn.close()

    assert admin_role == 1
    assert customer_role == 0


def test_empty_admin_allowlist_revokes_all_admin_roles(
    admin_auth_client, monkeypatch
):
    monkeypatch.setenv("ADMIN_EMAILS", "")

    synchronize_admin_accounts()

    conn = db.get_connection()
    admin_count = conn.execute(
        "SELECT COUNT(*) FROM users WHERE is_admin = 1"
    ).fetchone()[0]
    conn.close()

    assert admin_count == 0


def test_user_schema_defaults_new_accounts_to_non_admin(admin_auth_client):
    conn = db.get_connection()
    customer_role = conn.execute(
        "SELECT is_admin FROM users WHERE email = ?",
        ("customer@example.com",),
    ).fetchone()["is_admin"]
    conn.close()

    assert customer_role == 0


def test_existing_user_table_migrates_with_admin_disabled_by_default(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "legacy-users.db"
    conn = sqlite3.connect(database_path)
    conn.execute(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
        ("Legacy customer", "legacy@example.com", "", "2026-01-01T00:00:00"),
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", str(database_path))

    db.init_db()

    conn = db.get_connection()
    migrated_role = conn.execute(
        "SELECT is_admin FROM users WHERE email = ?", ("legacy@example.com",)
    ).fetchone()["is_admin"]
    conn.close()
    assert migrated_role == 0
