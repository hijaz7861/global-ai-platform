"""PostgreSQL integration tests for refresh-token replay under concurrent requests.

These tests run only in the dedicated PostgreSQL CI job after Alembic migrations.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.main import app

pytestmark = pytest.mark.skipif(
    not os.getenv("DATABASE_URL", "").startswith("postgresql"),
    reason="Dedicated PostgreSQL integration database is required",
)


def test_concurrent_refresh_replay_revokes_session_family():
    email = f"postgres-refresh-{uuid4().hex}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        refresh_token = login.json()["refresh_token"]

    def refresh_once():
        with TestClient(app) as client:
            return client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: refresh_once(), range(2)))

    assert sorted(response.status_code for response in responses) == [200, 401]
    successful = next(response for response in responses if response.status_code == 200)
    access = successful.json()["access_token"]
    with TestClient(app) as client:
        protected = client.get(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {access}"},
        )
    # Concurrent reuse is treated as a suspected theft and invalidates the family.
    assert protected.status_code == 401



def test_concurrent_orders_cannot_oversell_single_inventory_unit(
    monkeypatch, verified_user_factory, active_supplier_role_factory
):
    suffix = uuid4().hex
    seller_email = f"postgres-seller-{suffix}@example.com"
    role_admin_email = f"postgres-role-admin-{suffix}@example.com"
    buyer_one_email = f"postgres-buyer-one-{suffix}@example.com"
    buyer_two_email = f"postgres-buyer-two-{suffix}@example.com"

    def register_and_login(client, email):
        return verified_user_factory(client, email)

    with TestClient(app) as client:
        seller_token = register_and_login(client, seller_email)
        organization = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={"name": f"Concurrent Stock {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        active_supplier_role_factory(
            client, seller_token, organization_id, admin_email=role_admin_email
        )
        listing = client.post(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "title": "Single Inventory Unit",
                "description": "PostgreSQL concurrency test",
                "price_minor": 500,
                "currency": "PKR",
                "inventory_quantity": 1,
            },
        )
        assert listing.status_code == 201, listing.text
        listing_id = listing.json()["id"]
        published = client.post(
            f"/api/v1/organizations/{organization_id}/listings/{listing_id}/publish",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert published.status_code == 200, published.text
        buyer_one = register_and_login(client, buyer_one_email)
        buyer_two = register_and_login(client, buyer_two_email)

    def order_once(args):
        buyer_token, key = args
        with TestClient(app) as client:
            return client.post(
                "/api/v1/orders",
                headers={
                    "Authorization": f"Bearer {buyer_token}",
                    "Idempotency-Key": key,
                },
                json={"listing_id": listing_id, "quantity": 1},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(
            order_once,
            [(buyer_one, f"pg-stock-{suffix}-one"), (buyer_two, f"pg-stock-{suffix}-two")],
        ))

    assert sorted(response.status_code for response in responses) == [201, 409], [
        (response.status_code, response.text) for response in responses
    ]
    with TestClient(app) as client:
        remaining = client.get(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert remaining.status_code == 200, remaining.text
        assert next(item for item in remaining.json() if item["id"] == listing_id)["inventory_quantity"] == 0
        orders_one = client.get("/api/v1/orders", headers={"Authorization": f"Bearer {buyer_one}"})
        orders_two = client.get("/api/v1/orders", headers={"Authorization": f"Bearer {buyer_two}"})
        assert orders_one.status_code == 200
        assert orders_two.status_code == 200
        assert len(orders_one.json()) + len(orders_two.json()) == 1


def test_concurrent_overlapping_accounting_periods_are_serialized_per_tenant():
    from datetime import datetime, timedelta, timezone

    suffix = uuid4().hex
    email = f"postgres-period-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        organization = client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": f"Period Race {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]

    today = datetime.now(timezone.utc).date()
    period_payloads = [
        {
            "name": "Concurrent Period A",
            "starts_on": today.isoformat(),
            "ends_on": (today + timedelta(days=30)).isoformat(),
        },
        {
            "name": "Concurrent Period B",
            "starts_on": (today + timedelta(days=1)).isoformat(),
            "ends_on": (today + timedelta(days=31)).isoformat(),
        },
    ]

    def create_period(payload):
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{organization_id}/accounting-periods",
                headers=headers,
                json=payload,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(create_period, period_payloads))

    assert sorted(response.status_code for response in responses) == [201, 409], [
        (response.status_code, response.text) for response in responses
    ]
    with TestClient(app) as client:
        periods = client.get(
            f"/api/v1/organizations/{organization_id}/accounting-periods",
            headers=headers,
        )
    assert periods.status_code == 200, periods.text
    assert len(periods.json()) == 1



def test_audit_events_are_database_enforced_append_only():
    suffix = uuid4().hex
    email = f"postgres-audit-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        organization = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            json={"name": f"Append-only audit {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text

    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            event_id = connection.scalar(
                text(
                    "SELECT id FROM audit_events "
                    "WHERE organization_id = :org_id AND action = 'organization.created' "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"org_id": organization.json()["id"]},
            )
        assert event_id

        with pytest.raises(DBAPIError, match="audit_events are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE audit_events SET action = 'tampered' WHERE id = :event_id"),
                    {"event_id": event_id},
                )

        with pytest.raises(DBAPIError, match="audit_events are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM audit_events WHERE id = :event_id"),
                    {"event_id": event_id},
                )
    finally:
        engine.dispose()



def test_accounting_period_overlap_is_rejected_by_database_trigger():
    from datetime import datetime, timedelta, timezone

    suffix = uuid4().hex
    email = f"postgres-period-trigger-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        organization = client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": f"Period trigger {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        today = datetime.now(timezone.utc).date()
        period = client.post(
            f"/api/v1/organizations/{organization_id}/accounting-periods",
            headers=headers,
            json={
                "name": "Original period",
                "starts_on": today.isoformat(),
                "ends_on": (today + timedelta(days=30)).isoformat(),
            },
        )
        assert period.status_code == 201, period.text

    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            user_id = connection.scalar(
                text("SELECT id FROM users WHERE email = :email"),
                {"email": email},
            )
        assert user_id
        with pytest.raises(DBAPIError, match="accounting periods must not overlap"):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO accounting_periods
                            (id, organization_id, name, starts_on, ends_on, status,
                             created_by_user_id, created_at)
                        VALUES
                            (:id, :org_id, :name, :starts_on, :ends_on, 'open',
                             :user_id, CURRENT_TIMESTAMP)
                        """
                    ),
                    {
                        "id": str(uuid4()),
                        "org_id": organization_id,
                        "name": "Direct SQL overlapping period",
                        "starts_on": today + timedelta(days=1),
                        "ends_on": today + timedelta(days=40),
                        "user_id": user_id,
                    },
                )
    finally:
        engine.dispose()


def test_concurrent_order_cancellation_releases_inventory_exactly_once(
    monkeypatch, verified_user_factory, active_supplier_role_factory
):
    suffix = uuid4().hex
    seller_email = f"postgres-cancel-seller-{suffix}@example.com"
    role_admin_email = f"postgres-cancel-role-admin-{suffix}@example.com"
    buyer_email = f"postgres-cancel-buyer-{suffix}@example.com"

    def register_and_login(client, email):
        return verified_user_factory(client, email)

    with TestClient(app) as client:
        seller_token = register_and_login(client, seller_email)
        organization = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={"name": f"Concurrent Cancel {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        active_supplier_role_factory(
            client, seller_token, organization_id, admin_email=role_admin_email
        )
        listing = client.post(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "title": "Cancellation Race Inventory",
                "description": "Stock must only be released once",
                "price_minor": 500,
                "currency": "PKR",
                "inventory_quantity": 1,
            },
        )
        assert listing.status_code == 201, listing.text
        listing_id = listing.json()["id"]
        published = client.post(
            f"/api/v1/organizations/{organization_id}/listings/{listing_id}/publish",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert published.status_code == 200, published.text
        buyer_token = register_and_login(client, buyer_email)
        created = client.post(
            "/api/v1/orders",
            headers={
                "Authorization": f"Bearer {buyer_token}",
                "Idempotency-Key": f"pg-cancel-order-{suffix}",
            },
            json={"listing_id": listing_id, "quantity": 1},
        )
        assert created.status_code == 201, created.text
        order_id = created.json()["id"]

    def cancel_once():
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/orders/{order_id}/cancel",
                headers={"Authorization": f"Bearer {buyer_token}"},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: cancel_once(), range(2)))

    assert [response.status_code for response in responses] == [200, 200], [
        (response.status_code, response.text) for response in responses
    ]
    assert all(response.json()["status"] == "cancelled" for response in responses)
    with TestClient(app) as client:
        listing_response = client.get(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
    assert listing_response.status_code == 200, listing_response.text
    inventory = next(item for item in listing_response.json() if item["id"] == listing_id)
    assert inventory["inventory_quantity"] == 1, "Concurrent cancellation must not double-release inventory"


def test_concurrent_cancel_and_expiry_release_inventory_exactly_once(
    monkeypatch, verified_user_factory, active_supplier_role_factory
):
    from datetime import datetime, timedelta, timezone

    from app.core.config import settings

    suffix = uuid4().hex
    admin_email = f"postgres-expiry-admin-{suffix}@example.com"
    seller_email = f"postgres-expiry-seller-{suffix}@example.com"
    buyer_email = f"postgres-expiry-buyer-{suffix}@example.com"
    monkeypatch.setattr(settings, "platform_admin_emails", admin_email)

    def register_and_login(client, email):
        return verified_user_factory(client, email)

    with TestClient(app) as client:
        admin_token = register_and_login(client, admin_email)
        seller_token = register_and_login(client, seller_email)
        organization = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={"name": f"Expiry Race {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        role_admin_email = f"postgres-expiry-role-admin-{suffix}@example.com"
        active_supplier_role_factory(
            client, seller_token, organization_id, admin_email=role_admin_email
        )
        monkeypatch.setattr(settings, "platform_admin_emails", admin_email)
        listing = client.post(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
            json={
                "title": "Expiry Race Stock",
                "description": "Cancel and expiry must release stock once",
                "price_minor": 700,
                "currency": "PKR",
                "inventory_quantity": 1,
            },
        )
        assert listing.status_code == 201, listing.text
        listing_id = listing.json()["id"]
        published = client.post(
            f"/api/v1/organizations/{organization_id}/listings/{listing_id}/publish",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
        assert published.status_code == 200, published.text
        buyer_token = register_and_login(client, buyer_email)
        created = client.post(
            "/api/v1/orders",
            headers={
                "Authorization": f"Bearer {buyer_token}",
                "Idempotency-Key": f"pg-expiry-race-{suffix}",
            },
            json={"listing_id": listing_id, "quantity": 1},
        )
        assert created.status_code == 201, created.text
        order_id = created.json()["id"]

    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE orders SET expires_at = :expiry WHERE id = :order_id"),
                {"expiry": datetime.now(timezone.utc) - timedelta(minutes=1), "order_id": order_id},
            )
    finally:
        engine.dispose()

    def cancel_order():
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/orders/{order_id}/cancel",
                headers={"Authorization": f"Bearer {buyer_token}"},
            )

    def expire_orders():
        with TestClient(app) as client:
            return client.post(
                "/api/v1/platform/orders/expire-pending",
                headers={"Authorization": f"Bearer {admin_token}"},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        cancel_future = pool.submit(cancel_order)
        expiry_future = pool.submit(expire_orders)
        cancelled = cancel_future.result()
        expired = expiry_future.result()

    assert cancelled.status_code in {200, 409}, cancelled.text
    assert expired.status_code == 200, expired.text
    with TestClient(app) as client:
        order = client.get(
            f"/api/v1/orders/{order_id}",
            headers={"Authorization": f"Bearer {buyer_token}"},
        )
        seller_listings = client.get(
            f"/api/v1/organizations/{organization_id}/listings",
            headers={"Authorization": f"Bearer {seller_token}"},
        )
    assert order.status_code == 200, order.text
    assert order.json()["status"] in {"cancelled", "expired"}
    assert seller_listings.status_code == 200, seller_listings.text
    inventory = next(item for item in seller_listings.json() if item["id"] == listing_id)
    assert inventory["inventory_quantity"] == 1, "Cancellation and expiry race must not double-release stock"


def test_concurrent_reconciliation_windows_and_database_overlap_trigger():
    from datetime import datetime, timedelta, timezone

    suffix = uuid4().hex
    email = f"postgres-recon-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        organization = client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": f"Reconciliation Race {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        account = client.post(
            f"/api/v1/organizations/{organization_id}/accounts",
            headers=headers,
            json={"code": "1000", "name": "Bank Cash", "account_type": "asset", "currency": "PKR"},
        )
        assert account.status_code == 201, account.text
        account_id = account.json()["id"]

    today = datetime.now(timezone.utc).date()
    windows = [
        {"start": today, "end": today + timedelta(days=30)},
        {"start": today + timedelta(days=1), "end": today + timedelta(days=31)},
    ]

    def create_window(window):
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{organization_id}/reconciliations",
                headers=headers,
                json={
                    "account_id": account_id,
                    "statement_start_date": window["start"].isoformat(),
                    "statement_end_date": window["end"].isoformat(),
                    "opening_balance_minor": 0,
                    "closing_balance_minor": 0,
                },
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(create_window, windows))
    assert sorted(response.status_code for response in responses) == [201, 409], [
        (response.status_code, response.text) for response in responses
    ]
    created = next(response for response in responses if response.status_code == 201).json()
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            user_id = connection.scalar(
                text("SELECT id FROM users WHERE email = :email"),
                {"email": email},
            )
        assert user_id
        with pytest.raises(DBAPIError, match="bank reconciliation statement windows must not overlap"):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO bank_reconciliation_sessions
                            (id, organization_id, account_id, created_by_user_id,
                             statement_start_date, statement_end_date,
                             opening_balance_minor, closing_balance_minor, status, created_at)
                        VALUES
                            (:id, :org_id, :account_id, :user_id, :start_date, :end_date,
                             0, 0, 'open', CURRENT_TIMESTAMP)
                        """
                    ),
                    {
                        "id": str(uuid4()),
                        "org_id": organization_id,
                        "account_id": account_id,
                        "user_id": user_id,
                        "start_date": created["statement_start_date"],
                        "end_date": created["statement_end_date"],
                    },
                )
    finally:
        engine.dispose()


def test_concurrent_reconciliation_match_cannot_reuse_journal_line():
    from datetime import datetime, timezone

    suffix = uuid4().hex
    email = f"postgres-recon-match-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        organization = client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": f"Reconciliation Match Race {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        cash = client.post(
            f"/api/v1/organizations/{organization_id}/accounts",
            headers=headers,
            json={"code": "1000", "name": "Bank Cash", "account_type": "asset", "currency": "PKR"},
        )
        revenue = client.post(
            f"/api/v1/organizations/{organization_id}/accounts",
            headers=headers,
            json={"code": "4000", "name": "Revenue", "account_type": "revenue", "currency": "PKR"},
        )
        assert cash.status_code == 201 and revenue.status_code == 201
        entry = client.post(
            f"/api/v1/organizations/{organization_id}/journal-entries",
            headers={**headers, "Idempotency-Key": f"pg-recon-entry-{suffix}"},
            json={
                "description": "Bank receipt",
                "lines": [
                    {"account_id": cash.json()["id"], "debit_minor": 500, "credit_minor": 0},
                    {"account_id": revenue.json()["id"], "debit_minor": 0, "credit_minor": 500},
                ],
            },
        )
        assert entry.status_code == 201, entry.text
        cash_line_id = next(
            line["id"] for line in entry.json()["lines"] if line["account_id"] == cash.json()["id"]
        )
        today = datetime.now(timezone.utc).date().isoformat()
        session = client.post(
            f"/api/v1/organizations/{organization_id}/reconciliations",
            headers=headers,
            json={
                "account_id": cash.json()["id"],
                "statement_start_date": today,
                "statement_end_date": today,
                "opening_balance_minor": 0,
                "closing_balance_minor": 1000,
            },
        )
        assert session.status_code == 201, session.text
        session_id = session.json()["id"]
        line_ids = []
        for reference in ("MATCH-RACE-1", "MATCH-RACE-2"):
            line = client.post(
                f"/api/v1/organizations/{organization_id}/reconciliations/{session_id}/lines",
                headers=headers,
                json={
                    "statement_date": today,
                    "description": f"Bank receipt {reference}",
                    "amount_minor": 500,
                    "external_reference": reference,
                },
            )
            assert line.status_code == 201, line.text
            line_ids.append(line.json()["id"])

    def match_once(line_id):
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{organization_id}/reconciliations/{session_id}/lines/{line_id}/match",
                headers=headers,
                json={"journal_line_id": cash_line_id},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(match_once, line_ids))
    assert sorted(response.status_code for response in responses) == [200, 409], [
        (response.status_code, response.text) for response in responses
    ]
    with TestClient(app) as client:
        lines = client.get(
            f"/api/v1/organizations/{organization_id}/reconciliations/{session_id}/lines",
            headers=headers,
        )
    assert lines.status_code == 200, lines.text
    assert sum(line["matched_journal_line_id"] is not None for line in lines.json()) == 1


def test_journal_posting_serializes_with_period_closure_and_trigger_blocks_closed_period():
    from datetime import datetime, timedelta, timezone

    suffix = uuid4().hex
    email = f"postgres-period-post-{suffix}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        organization = client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": f"Posting Closure Race {suffix[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]
        cash = client.post(
            f"/api/v1/organizations/{organization_id}/accounts",
            headers=headers,
            json={"code": "1000", "name": "Cash", "account_type": "asset", "currency": "PKR"},
        )
        revenue = client.post(
            f"/api/v1/organizations/{organization_id}/accounts",
            headers=headers,
            json={"code": "4000", "name": "Revenue", "account_type": "revenue", "currency": "PKR"},
        )
        assert cash.status_code == 201 and revenue.status_code == 201
        today = datetime.now(timezone.utc).date()
        period = client.post(
            f"/api/v1/organizations/{organization_id}/accounting-periods",
            headers=headers,
            json={
                "name": "Current accounting period",
                "starts_on": (today - timedelta(days=1)).isoformat(),
                "ends_on": (today + timedelta(days=1)).isoformat(),
            },
        )
        assert period.status_code == 201, period.text
        period_id = period.json()["id"]

    def post_journal():
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{organization_id}/journal-entries",
                headers={**headers, "Idempotency-Key": f"pg-close-race-{suffix}"},
                json={
                    "description": "Concurrent period posting",
                    "lines": [
                        {"account_id": cash.json()["id"], "debit_minor": 250, "credit_minor": 0},
                        {"account_id": revenue.json()["id"], "debit_minor": 0, "credit_minor": 250},
                    ],
                },
            )

    def close_period():
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{organization_id}/accounting-periods/{period_id}/close",
                headers=headers,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        post_future = pool.submit(post_journal)
        close_future = pool.submit(close_period)
        posted = post_future.result()
        closed = close_future.result()

    assert closed.status_code == 200, closed.text
    assert posted.status_code in {201, 409}, posted.text
    if posted.status_code == 201:
        posted_at = datetime.fromisoformat(posted.json()["created_at"].replace("Z", "+00:00"))
        closed_at = datetime.fromisoformat(closed.json()["closed_at"].replace("Z", "+00:00"))
        assert posted_at <= closed_at, "Posting that succeeds in the race must commit before closure"

    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            user_id = connection.scalar(
                text("SELECT id FROM users WHERE email = :email"),
                {"email": email},
            )
        assert user_id
        with pytest.raises(DBAPIError, match="no open accounting period covers journal entry date"):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        """
                        INSERT INTO journal_entries
                            (id, organization_id, created_by_user_id, idempotency_key,
                             request_fingerprint, description, currency, total_minor,
                             status, created_at)
                        VALUES
                            (:id, :org_id, :user_id, :key, :fingerprint, 'Direct SQL after close',
                             'PKR', 100, 'posted', CURRENT_TIMESTAMP)
                        """
                    ),
                    {
                        "id": str(uuid4()),
                        "org_id": organization_id,
                        "user_id": user_id,
                        "key": f"pg-direct-after-close-{suffix}",
                        "fingerprint": "a" * 64,
                    },
                )
    finally:
        engine.dispose()


def test_concurrent_procurement_awards_accept_exactly_one_supplier_quote(monkeypatch):
    from app.core.config import settings
    from app.api.routes import identity as identity_routes

    verification_tokens: dict[str, str] = {}
    monkeypatch.setattr(
        identity_routes,
        "send_email_verification",
        lambda email, token: verification_tokens.__setitem__(email, token),
    )
    suffix = uuid4().hex
    password = "correct-horse-battery-12"
    admin_email = f"postgres-proc-admin-{suffix}@example.com"
    buyer_email = f"postgres-proc-buyer-{suffix}@example.com"
    supplier_emails = [
        f"postgres-proc-supplier-one-{suffix}@example.com",
        f"postgres-proc-supplier-two-{suffix}@example.com",
    ]
    monkeypatch.setattr(settings, "platform_admin_emails", admin_email)

    def register_and_login(client, email):
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        raw_token = verification_tokens.pop(email)
        verified = client.post(
            "/api/v1/auth/email-verification/confirm",
            json={"token": raw_token},
        )
        assert verified.status_code == 204, verified.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        return login.json()["access_token"]

    with TestClient(app) as client:
        admin_token = register_and_login(client, admin_email)
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        configured_role = client.patch(
            "/api/v1/platform/role-definitions/supplier",
            headers=admin_headers,
            json={"fee_amount_minor": 100, "fee_currency": "PKR", "min_age": 18, "is_active": True},
        )
        assert configured_role.status_code == 200, configured_role.text
        buyer_token = register_and_login(client, buyer_email)
        buyer_org = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {buyer_token}"},
            json={"name": f"Procurement Buyer {suffix[:8]}"},
        )
        assert buyer_org.status_code == 201, buyer_org.text
        buyer_org_id = buyer_org.json()["id"]
        buyer_headers = {"Authorization": f"Bearer {buyer_token}"}

        supplier_tokens = []
        supplier_org_ids = []
        for index, email in enumerate(supplier_emails, start=1):
            token = register_and_login(client, email)
            supplier_tokens.append(token)
            organization = client.post(
                "/api/v1/organizations",
                headers={"Authorization": f"Bearer {token}"},
                json={"name": f"Procurement Supplier {index} {suffix[:6]}"},
            )
            assert organization.status_code == 201, organization.text
            supplier_org_id = organization.json()["id"]
            supplier_org_ids.append(supplier_org_id)
            profile = client.post(
                f"/api/v1/organizations/{supplier_org_id}/supplier-profile",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "legal_name": f"Procurement Supplier {index} Ltd",
                    "business_type": "manufacturer",
                    "country_code": "PK",
                    "contact_email": f"proc-supplier-{index}-{suffix}@example.com",
                    "description": "PostgreSQL award concurrency test",
                },
            )
            assert profile.status_code == 201, profile.text
            submitted = client.post(
                f"/api/v1/organizations/{supplier_org_id}/supplier-profile/submit",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert submitted.status_code == 200, submitted.text
            reviewed = client.post(
                f"/api/v1/platform/supplier-submissions/{profile.json()['id']}/review",
                headers=admin_headers,
                json={"decision": "approved", "notes": "CI test approval"},
            )
            assert reviewed.status_code == 200, reviewed.text
            entitlement = client.post(
                "/api/v1/me/role-entitlements",
                headers={"Authorization": f"Bearer {token}"},
                json={"role_key": "supplier", "organization_id": supplier_org_id},
            )
            assert entitlement.status_code == 201, entitlement.text
            role_review = client.post(
                f"/api/v1/platform/role-entitlements/{entitlement.json()['id']}/review",
                headers=admin_headers,
                json={"decision": "approve", "payment_verified": True, "age_verified": True},
            )
            assert role_review.status_code == 200, role_review.text
            assert role_review.json()["status"] == "active"

        request = client.post(
            f"/api/v1/organizations/{buyer_org_id}/procurement-requests",
            headers=buyer_headers,
            json={
                "title": "Concurrent award request",
                "description": "Only one quote may win",
                "quantity": 10,
                "currency": "PKR",
            },
        )
        assert request.status_code == 201, request.text
        request_id = request.json()["id"]
        quote_ids = []
        for index, (supplier_org_id, token) in enumerate(zip(supplier_org_ids, supplier_tokens), start=1):
            quote = client.post(
                f"/api/v1/organizations/{supplier_org_id}/procurement-requests/{request_id}/quotes",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "unit_price_minor": 100 + index,
                    "currency": "PKR",
                    "lead_time_days": index,
                    "notes": f"Offer {index}",
                },
            )
            assert quote.status_code == 201, quote.text
            quote_ids.append(quote.json()["id"])

    def award_once(quote_id):
        with TestClient(app) as client:
            return client.post(
                f"/api/v1/organizations/{buyer_org_id}/procurement-requests/{request_id}/award",
                headers=buyer_headers,
                json={"quote_id": quote_id},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(award_once, quote_ids))
    assert sorted(response.status_code for response in responses) == [200, 409], [
        (response.status_code, response.text) for response in responses
    ]
    with TestClient(app) as client:
        quotes = client.get(
            f"/api/v1/organizations/{buyer_org_id}/procurement-requests/{request_id}/quotes",
            headers=buyer_headers,
        )
        requests = client.get(
            f"/api/v1/organizations/{buyer_org_id}/procurement-requests",
            headers=buyer_headers,
        )
    assert quotes.status_code == 200, quotes.text
    assert requests.status_code == 200, requests.text
    statuses = [quote["status"] for quote in quotes.json()]
    assert statuses.count("accepted") == 1
    assert statuses.count("rejected") == 1
    awarded = [item for item in requests.json() if item["id"] == request_id]
    assert len(awarded) == 1 and awarded[0]["status"] == "awarded"
def test_concurrent_ai_task_claim_is_granted_to_exactly_one_worker():
    from sqlalchemy.orm import sessionmaker

    from app.ai.runtime.tasks import claim_next_task, create_task
    from app.models import AITask, AITaskEvent, Organization, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user = User(email=f"postgres-ai-task-{suffix}@example.com", password_hash="test-hash")
            organization = Organization(name=f"AI Task Claim {suffix[:8]}")
            db.add_all([user, organization])
            db.commit()
            db.refresh(user)
            db.refresh(organization)
            task, created = create_task(
                db,
                organization_id=organization.id,
                actor_user_id=user.id,
                task_type="agent.inspect",
                title="Concurrent worker claim",
                input_payload={"scope": "read-only"},
                idempotency_key=f"pg-ai-task-{suffix}",
            )
            assert created is True
            task_id = task.id

        def claim(worker_id: str) -> str | None:
            with factory() as db:
                claimed = claim_next_task(db, worker_id=worker_id, lease_seconds=30)
                return claimed.id if claimed is not None else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(claim, ["worker-a", "worker-b"]))

        assert claims.count(task_id) == 1
        assert claims.count(None) == 1
        with factory() as db:
            stored = db.get(AITask, task_id)
            assert stored is not None
            assert stored.status == "running"
            assert stored.attempt_count == 1
            claim_events = db.query(AITaskEvent).filter(
                AITaskEvent.task_id == task_id,
                AITaskEvent.event_type == "claimed",
            ).count()
            assert claim_events == 1
    finally:
        engine.dispose()



def test_postgres_memory_isolation_separates_users_and_organizations():
    from sqlalchemy.orm import sessionmaker

    from app.ai.memory.service import create_memory, search_memories
    from app.models import Organization, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user_a = User(email=f"pg-memory-a-{suffix}@example.com", password_hash="test-hash")
            user_b = User(email=f"pg-memory-b-{suffix}@example.com", password_hash="test-hash")
            org_a = Organization(name=f"Memory Tenant A {suffix[:8]}")
            org_b = Organization(name=f"Memory Tenant B {suffix[:8]}")
            db.add_all([user_a, user_b, org_a, org_b])
            db.commit()
            db.refresh(user_a)
            db.refresh(user_b)
            db.refresh(org_a)
            db.refresh(org_b)
            private = create_memory(
                db, actor_user_id=user_a.id, scope="user", organization_id=None,
                memory_type="preference", content="Private user memory isolation sentinel",
            )
            shared_a = create_memory(
                db, actor_user_id=user_a.id, scope="organization", organization_id=org_a.id,
                memory_type="project", content="Tenant A shared memory isolation sentinel",
            )
            restricted_a = create_memory(
                db, actor_user_id=user_a.id, actor_role="owner", scope="organization",
                organization_id=org_a.id, memory_type="reference",
                content="Tenant A restricted memory sentinel", sensitivity="restricted",
            )
            shared_b = create_memory(
                db, actor_user_id=user_b.id, scope="organization", organization_id=org_b.id,
                memory_type="project", content="Tenant B shared memory isolation sentinel",
            )
            ids = {
                "user_a": user_a.id, "user_b": user_b.id,
                "org_a": org_a.id, "org_b": org_b.id,
                "private": private.id, "shared_a": shared_a.id,
                "restricted_a": restricted_a.id, "shared_b": shared_b.id,
            }

        def visible(actor: str, organization: str, role: str) -> set[str]:
            with factory() as db:
                return {
                    item.record.id for item in search_memories(
                        db, actor_user_id=actor, organization_id=organization, role=role
                    )
                }

        a_owner = visible(ids["user_a"], ids["org_a"], "owner")
        b_member_a = visible(ids["user_b"], ids["org_a"], "member")
        b_admin_a = visible(ids["user_b"], ids["org_a"], "admin")
        a_owner_b = visible(ids["user_a"], ids["org_b"], "owner")

        assert ids["private"] in a_owner
        assert ids["shared_a"] in a_owner
        assert ids["restricted_a"] in a_owner
        assert ids["private"] not in b_member_a
        assert ids["restricted_a"] not in b_member_a
        assert ids["restricted_a"] not in b_admin_a
        assert ids["shared_a"] not in a_owner_b
        assert ids["shared_b"] in a_owner_b
        assert ids["private"] in a_owner_b
    finally:
        engine.dispose()


def test_postgres_concurrent_memory_supersession_has_one_winner():
    from sqlalchemy.orm import sessionmaker

    from app.ai.memory.service import MemoryConflict, MemoryNotFound, create_memory
    from app.models import AIMemoryRecord, Organization, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user = User(email=f"pg-memory-race-{suffix}@example.com", password_hash="test-hash")
            organization = Organization(name=f"Memory Supersession {suffix[:8]}")
            db.add_all([user, organization])
            db.commit()
            db.refresh(user)
            db.refresh(organization)
            original = create_memory(
                db, actor_user_id=user.id, scope="user", organization_id=None,
                memory_type="project", content="Original version before concurrent correction",
            )
            user_id, original_id = user.id, original.id

        def supersede(index: int) -> str:
            with factory() as db:
                try:
                    replacement = create_memory(
                        db, actor_user_id=user_id, scope="user", organization_id=None,
                        memory_type="project", content=f"Concurrent corrected memory version {index}",
                        supersedes_id=original_id,
                    )
                    return replacement.id
                except (MemoryConflict, MemoryNotFound):
                    db.rollback()
                    return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(supersede, [1, 2]))

        assert sum(outcome != "conflict" for outcome in outcomes) == 1
        with factory() as db:
            original_row = db.get(AIMemoryRecord, original_id)
            active_count = db.query(AIMemoryRecord).filter(
                AIMemoryRecord.owner_user_id == user_id,
                AIMemoryRecord.scope == "user",
                AIMemoryRecord.status == "active",
            ).count()
            assert original_row is not None
            assert original_row.status == "superseded"
            assert active_count == 1
    finally:
        engine.dispose()


def test_concurrent_approval_nonce_consumption_is_single_use():
    from app.ai.postgres_nonce_store import PostgresNonceStore

    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    store = PostgresNonceStore(engine)
    nonce = f"concurrent-approval-{uuid4().hex}"

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda _: store.consume_nonce(nonce), range(24)))
        assert results.count(True) == 1
        assert results.count(False) == 23
        # A later attempt from another connection/process remains a replay.
        assert store.consume_nonce(nonce) is False
    finally:
        engine.dispose()



def test_postgres_concurrent_expiry_memory_purge_is_bounded_and_audited():
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.orm import sessionmaker

    from app.ai.memory.service import create_memory, purge_expired_memories
    from app.models import AIMemoryRecord, AuditEvent, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    now = datetime.now(timezone.utc)
    try:
        with factory() as db:
            user = User(
                email=f"pg-memory-expiry-{suffix}@example.com",
                password_hash="test-hash",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            expired_ids = []
            for index in range(4):
                record = create_memory(
                    db,
                    actor_user_id=user.id,
                    scope="user",
                    organization_id=None,
                    memory_type="reference",
                    content=f"PostgreSQL expired memory {index}",
                    expires_at=now + timedelta(days=1),
                )
                record.expires_at = now - timedelta(seconds=index + 1)
                expired_ids.append(record.id)
                db.commit()

        def purge_batch() -> int:
            with factory() as db:
                deleted = purge_expired_memories(db, limit=2, now=now)
                db.commit()
                return deleted

        with ThreadPoolExecutor(max_workers=2) as pool:
            counts = list(pool.map(lambda _: purge_batch(), range(2)))

        assert all(0 <= count <= 2 for count in counts)
        assert sum(counts) == 4
        with factory() as db:
            remaining = db.query(AIMemoryRecord).filter(
                AIMemoryRecord.id.in_(expired_ids)
            ).count()
            events = db.query(AuditEvent).filter(
                AuditEvent.action == "ai.memory.expired_purged",
                AuditEvent.entity_id.in_(expired_ids),
            ).all()
            assert remaining == 0
            assert len(events) == 4
            assert all(event.details == {"status": "expired_purged"} for event in events)
    finally:
        engine.dispose()



def test_provider_circuit_breaker_allows_only_one_concurrent_half_open_probe():
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.orm import sessionmaker

    from app.ai.provider_health import claim_provider_attempt, record_provider_failure

    suffix = uuid4().hex
    provider_name = f"postgres-circuit-{suffix[:12]}"
    model_name = f"model-{suffix}"
    now = datetime.now(timezone.utc)
    engine = create_engine(os.environ["DATABASE_URL"])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            record_provider_failure(
                db,
                provider_name=provider_name,
                model_name=model_name,
                retryable=True,
                failure_threshold=1,
                cooldown_seconds=1,
                error_code="http_5xx",
                now=now,
            )

        probe_time = now + timedelta(seconds=2)

        def claim_probe(_):
            with factory() as db:
                return claim_provider_attempt(
                    db,
                    provider_name=provider_name,
                    model_name=model_name,
                    probe_lease_seconds=60,
                    now=probe_time,
                )

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(claim_probe, range(8)))

        assert sum(results) == 1
    finally:
        engine.dispose()


def test_role_entitlement_events_are_immutable_in_postgresql(monkeypatch):
    from app.api.routes import identity as identity_routes

    verification_tokens: dict[str, str] = {}
    monkeypatch.setattr(
        identity_routes,
        "send_email_verification",
        lambda email, token: verification_tokens.__setitem__(email, token),
    )
    email = f"postgres-role-audit-{uuid4().hex}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        verified = client.post(
            "/api/v1/auth/email-verification/confirm",
            json={"token": verification_tokens.pop(email)},
        )
        assert verified.status_code == 204, verified.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        application = client.post(
            "/api/v1/me/role-entitlements",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
            json={"role_key": "student"},
        )
        assert application.status_code == 201, application.text
        entitlement_id = application.json()["id"]

    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            event_id = connection.execute(
                text(
                    "SELECT id FROM role_entitlement_events "
                    "WHERE entitlement_id = :entitlement_id ORDER BY created_at DESC LIMIT 1"
                ),
                {"entitlement_id": entitlement_id},
            ).scalar_one()

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE role_entitlement_events SET event_type = 'tampered' WHERE id = :event_id"),
                    {"event_id": event_id},
                )

        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM role_entitlement_events WHERE id = :event_id"),
                    {"event_id": event_id},
                )
    finally:
        engine.dispose()


def test_postgres_maintenance_expires_due_role_entitlements_and_is_idempotent():
    from datetime import datetime, timedelta, timezone

    from sqlalchemy.orm import sessionmaker

    from app.maintenance import run_maintenance_once
    from app.models import RoleEntitlementEvent, User, UserRoleEntitlement

    suffix = uuid4().hex
    now = datetime.now(timezone.utc)
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            users = [
                User(email=f"postgres-role-expiry-{index}-{suffix}@example.com", password_hash="test-hash")
                for index in range(2)
            ]
            db.add_all(users)
            db.flush()
            entitlements = [
                UserRoleEntitlement(
                    user_id=users[0].id,
                    role_key="student",
                    status="active",
                    payment_status="not_required",
                    fee_amount_minor=0,
                    fee_currency="PKR",
                    activated_at=now - timedelta(days=30),
                    expires_at=now - timedelta(seconds=1),
                ),
                UserRoleEntitlement(
                    user_id=users[1].id,
                    role_key="student",
                    status="suspended",
                    payment_status="not_required",
                    fee_amount_minor=0,
                    fee_currency="PKR",
                    activated_at=now - timedelta(days=30),
                    expires_at=now - timedelta(seconds=1),
                ),
            ]
            db.add_all(entitlements)
            db.commit()
            entitlement_ids = {item.id for item in entitlements}

        first = run_maintenance_once(factory, role_entitlement_limit=10, now=now)
        assert first["expired_role_entitlements"] == 2
        assert set(first["expired_role_entitlement_ids"]) == entitlement_ids

        second = run_maintenance_once(factory, role_entitlement_limit=10, now=now)
        assert second["expired_role_entitlements"] == 0
        assert second["expired_role_entitlement_ids"] == []

        with factory() as db:
            statuses = {
                item.id: item.status
                for item in db.query(UserRoleEntitlement).filter(
                    UserRoleEntitlement.id.in_(entitlement_ids)
                ).all()
            }
            assert statuses == {item_id: "expired" for item_id in entitlement_ids}
            events = db.query(RoleEntitlementEvent).filter(
                RoleEntitlementEvent.entitlement_id.in_(entitlement_ids),
                RoleEntitlementEvent.event_type == "expired",
            ).all()
            assert len(events) == 2
            assert {event.details["previous_status"] for event in events} == {"active", "suspended"}
    finally:
        engine.dispose()


def test_postgres_role_entitlement_uniqueness_is_isolated_by_global_and_org_scope(monkeypatch):
    from app.api.routes import identity as identity_routes

    verification_tokens: dict[str, str] = {}
    monkeypatch.setattr(
        identity_routes,
        "send_email_verification",
        lambda email, token: verification_tokens.__setitem__(email, token),
    )
    email = f"postgres-role-unique-{uuid4().hex}@example.com"
    password = "correct-horse-battery-12"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text
        verified = client.post(
            "/api/v1/auth/email-verification/confirm",
            json={"token": verification_tokens.pop(email)},
        )
        assert verified.status_code == 204, verified.text
        login = client.post(
            "/api/v1/auth/token",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        organization = client.post(
            "/api/v1/organizations",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": f"Role uniqueness {uuid4().hex[:8]}"},
        )
        assert organization.status_code == 201, organization.text
        organization_id = organization.json()["id"]

    def apply(scope: str):
        payload = {"role_key": "student"}
        if scope == "organization":
            payload["organization_id"] = organization_id
        with TestClient(app) as client:
            return client.post(
                "/api/v1/me/role-entitlements",
                headers={"Authorization": f"Bearer {token}"},
                json=payload,
            )

    for scope in ("global", "organization"):
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: apply(scope), range(2)))
        assert sorted(response.status_code for response in responses) == [201, 409], [
            (response.status_code, response.text) for response in responses
        ]

    with TestClient(app) as client:
        rows = client.get(
            "/api/v1/me/role-entitlements",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert rows.status_code == 200, rows.text
    assert {
        row["organization_id"] for row in rows.json() if row["role_key"] == "student"
    } == {None, organization_id}



def test_postgres_construction_composite_tenant_keys_and_decimal_boq():
    from decimal import Decimal
    from sqlalchemy.orm import sessionmaker
    from app.models import ConstructionBoqItem, ConstructionClient, ConstructionProject, Organization, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user = User(email=f"postgres-construction-{suffix}@example.com", password_hash="test-hash")
            org_a = Organization(name=f"Construction A {suffix[:8]}")
            org_b = Organization(name=f"Construction B {suffix[:8]}")
            db.add_all([user, org_a, org_b])
            db.flush()
            user_id, org_b_id = user.id, org_b.id
            client = ConstructionClient(organization_id=org_a.id, created_by_user_id=user.id,
                display_name="Construction Client", city="Lahore")
            db.add(client)
            db.flush()
            project = ConstructionProject(organization_id=org_a.id, client_id=client.id,
                created_by_user_id=user.id, title="Composite tenant test", work_type="grey_structure",
                contract_type="labour_material", contract_amount_minor=250000, currency="PKR")
            db.add(project)
            db.flush()
            item = ConstructionBoqItem(organization_id=org_a.id, project_id=project.id,
                created_by_user_id=user.id, line_number=1, item_name="Cement", unit="bag",
                quantity=Decimal("0.001"), unit_rate_minor=500, line_total_minor=1)
            db.add(item)
            db.commit()
            project_id, client_id = project.id, client.id
            assert item.line_total_minor == 1

        with factory() as db:
            db.add(ConstructionProject(organization_id=org_b_id, client_id=client_id,
                created_by_user_id=user_id, title="Cross-tenant client reference",
                work_type="grey_structure", contract_type="labour_material"))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
            db.add(ConstructionBoqItem(organization_id=org_b_id, project_id=project_id,
                created_by_user_id=user_id, line_number=2, item_name="Cross-tenant BOQ",
                unit="bag", quantity=Decimal("1.000"), unit_rate_minor=100, line_total_minor=100))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()

    finally:
        engine.dispose()



def test_postgres_construction_cashbook_enforces_project_and_journal_tenant_keys():
    from sqlalchemy.orm import sessionmaker
    from app.models import (
        Account, ConstructionCashbookEntry, ConstructionClient, ConstructionProject,
        JournalEntry, JournalLine, Organization, User,
    )

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user = User(email=f"postgres-cashbook-{suffix}@example.com", password_hash="test-hash")
            org_a = Organization(name=f"Cashbook A {suffix[:8]}")
            org_b = Organization(name=f"Cashbook B {suffix[:8]}")
            db.add_all([user, org_a, org_b])
            db.flush()
            client_a = ConstructionClient(
                organization_id=org_a.id, created_by_user_id=user.id, display_name="Cashbook A"
            )
            client_b = ConstructionClient(
                organization_id=org_b.id, created_by_user_id=user.id, display_name="Cashbook B"
            )
            db.add_all([client_a, client_b])
            db.flush()
            project_a = ConstructionProject(
                organization_id=org_a.id, client_id=client_a.id, created_by_user_id=user.id,
                title="Cashbook project A", work_type="grey_structure", contract_type="labour_material",
                contract_amount_minor=100000, currency="PKR", status="approved",
            )
            project_b = ConstructionProject(
                organization_id=org_b.id, client_id=client_b.id, created_by_user_id=user.id,
                title="Cashbook project B", work_type="grey_structure", contract_type="labour_material",
                contract_amount_minor=100000, currency="PKR", status="approved",
            )
            db.add_all([project_a, project_b])
            cash = Account(
                organization_id=org_a.id, code="1000", name="Cash",
                account_type="asset", currency="PKR", is_active=True,
            )
            revenue = Account(
                organization_id=org_a.id, code="4000", name="Revenue",
                account_type="revenue", currency="PKR", is_active=True,
            )
            db.add_all([cash, revenue])
            db.flush()
            journal = JournalEntry(
                organization_id=org_a.id, created_by_user_id=user.id,
                idempotency_key=f"pg-cashbook-{suffix}", request_fingerprint="a" * 64,
                description="Cashbook integration test", currency="PKR", total_minor=1000, status="posted",
            )
            db.add(journal)
            db.flush()
            db.add_all([
                JournalLine(journal_entry_id=journal.id, account_id=cash.id, debit_minor=1000, credit_minor=0),
                JournalLine(journal_entry_id=journal.id, account_id=revenue.id, debit_minor=0, credit_minor=1000),
            ])
            valid = ConstructionCashbookEntry(
                organization_id=org_a.id, project_id=project_a.id, journal_entry_id=journal.id,
                created_by_user_id=user.id, direction="income", category="Advance",
                amount_minor=1000, currency="PKR",
            )
            db.add(valid)
            db.commit()
            cashbook_id = valid.id
            project_b_id, journal_id, user_id, org_b_id = project_b.id, journal.id, user.id, org_b.id

        with factory() as db:
            db.add(ConstructionCashbookEntry(
                organization_id=org_b_id, project_id=project_b_id, journal_entry_id=journal_id,
                created_by_user_id=user_id, direction="income", category="Cross-tenant journal",
                amount_minor=1000, currency="PKR",
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
        with pytest.raises(DBAPIError, match="construction_cashbook_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE construction_cashbook_entries SET category = 'tampered' WHERE id = :id"),
                    {"id": cashbook_id},
                )
        with pytest.raises(DBAPIError, match="construction_cashbook_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM construction_cashbook_entries WHERE id = :id"),
                    {"id": cashbook_id},
                )
    finally:
        engine.dispose()



def test_postgres_property_listing_and_bilateral_sale_workflow(
    monkeypatch, verified_user_factory
):
    """Exercise property migrations and row-lock state transitions on PostgreSQL."""
    from sqlalchemy import select

    from app.core.config import settings
    from app.db import SessionLocal
    from app.models import PropertyPayment, PropertyTransaction, User, UserPhoneVerification, utc_now

    suffix = uuid4().hex[:10]
    seller_email = f"property-seller-{suffix}@example.com"
    buyer_email = f"property-buyer-{suffix}@example.com"
    admin_email = f"property-admin-{suffix}@example.com"
    monkeypatch.setattr(settings, "platform_admin_emails", admin_email)

    with TestClient(app) as client:
        seller_token = verified_user_factory(client, seller_email)
        buyer_token = verified_user_factory(client, buyer_email)
        admin_token = verified_user_factory(client, admin_email)
        seller_headers = {"Authorization": f"Bearer {seller_token}"}
        buyer_headers = {"Authorization": f"Bearer {buyer_token}"}
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        with SessionLocal() as db:
            seller = db.scalar(select(User).where(User.email == seller_email))
            assert seller is not None
            db.add(UserPhoneVerification(
                user_id=seller.id, phone_e164="+923001234567", verified_at=utc_now()
            ))
            db.commit()

        created = client.post(
            "/api/v1/me/property-listings",
            headers=seller_headers,
            json={
                "property_type": "plot", "title": "PostgreSQL Test Plot",
                "city": "Lahore", "country": "Pakistan", "area_value": "5.00",
                "area_unit": "marla", "asking_price_minor": 5000000,
                "dispute_status": "unknown",
            },
        )
        assert created.status_code == 201, created.text
        listing_id = created.json()["listing"]["id"]
        listing_payment_id = created.json()["listing_fee_payment"]["id"]
        submitted = client.post(
            f"/api/v1/me/property-payments/{listing_payment_id}/submit",
            headers=seller_headers,
            json={"payment_method": "bank_transfer", "payment_reference": "PG-PROPERTY-LISTING-01"},
        )
        assert submitted.status_code == 200, submitted.text
        reviewed = client.post(
            f"/api/v1/platform/property-payments/{listing_payment_id}/review",
            headers=admin_headers,
            json={"decision": "verify", "evidence_checked": True, "notes": "PostgreSQL manual review"},
        )
        assert reviewed.status_code == 200, reviewed.text
        published = client.post(
            f"/api/v1/platform/property-listings/{listing_id}/review",
            headers=admin_headers,
            json={"decision": "publish", "evidence_checked": True, "notes": "PostgreSQL moderation"},
        )
        assert published.status_code == 200, published.text

        interest = client.post(f"/api/v1/properties/{listing_id}/interest", headers=buyer_headers)
        assert interest.status_code == 201, interest.text
        transaction_id = interest.json()["id"]
        buyer_confirmed = client.post(
            f"/api/v1/me/property-transactions/{transaction_id}/confirm-sale",
            headers=buyer_headers, json={"final_sale_price_minor": 5000000},
        )
        seller_confirmed = client.post(
            f"/api/v1/me/property-transactions/{transaction_id}/confirm-sale",
            headers=seller_headers, json={"final_sale_price_minor": 5000000},
        )
        assert buyer_confirmed.status_code == 200
        assert seller_confirmed.status_code == 200
        with SessionLocal() as db:
            transaction = db.get(PropertyTransaction, transaction_id)
            assert transaction is not None
            assert transaction.status == "sale_confirmed"
            assert transaction.buyer_commission_minor == 50000
            assert transaction.seller_commission_minor == 50000
            commission_payments = db.scalars(
                select(PropertyPayment).where(PropertyPayment.transaction_id == transaction_id)
            ).all()
            assert len(commission_payments) == 2

        for payment in commission_payments:
            payer_headers = buyer_headers if payment.payer_role == "buyer" else seller_headers
            submitted = client.post(
                f"/api/v1/me/property-payments/{payment.id}/submit",
                headers=payer_headers,
                json={
                    "payment_method": "bank_transfer",
                    "payment_reference": f"PG-{payment.payment_type}-01",
                },
            )
            assert submitted.status_code == 200, submitted.text
            reviewed = client.post(
                f"/api/v1/platform/property-payments/{payment.id}/review",
                headers=admin_headers,
                json={
                    "decision": "verify", "evidence_checked": True,
                    "notes": f"PostgreSQL {payment.payment_type} evidence checked",
                },
            )
            assert reviewed.status_code == 200, reviewed.text

        with SessionLocal() as db:
            transaction = db.get(PropertyTransaction, transaction_id)
            assert transaction is not None and transaction.status == "commission_settled"


def test_postgres_concurrent_property_commission_reviews_serialize_settlement():
    """Two simultaneous evidence reviews must not miss the final settlement transition."""
    from threading import Barrier

    from sqlalchemy import select

    from app.api.routes.property import _settle_property_commissions_if_complete
    from app.db import SessionLocal
    from app.models import PropertyListing, PropertyPayment, PropertyTransaction, User, utc_now

    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        seller = User(email=f"property-race-seller-{suffix}@example.com", password_hash="test-hash")
        buyer = User(email=f"property-race-buyer-{suffix}@example.com", password_hash="test-hash")
        db.add_all([seller, buyer])
        db.flush()
        listing = PropertyListing(
            listing_code=f"HJZ-RACE-{suffix.upper()}",
            seller_user_id=seller.id,
            seller_phone="+923001234567",
            property_type="plot",
            title="Concurrent commission settlement test",
            description="",
            city="Lahore",
            country="Pakistan",
            area_value=5,
            area_unit="marla",
            asking_price_minor=1_000_000,
            currency="PKR",
            dispute_status="unknown",
            seller_declaration="Seller has not confirmed dispute status.",
            title_verification_status="not_verified",
            listing_fee_minor=50_000,
            listing_fee_status="paid",
            listing_status="sold",
        )
        db.add(listing)
        db.flush()
        transaction = PropertyTransaction(
            transaction_code=f"HJZ-PT-RACE-{suffix.upper()}",
            listing_id=listing.id,
            buyer_user_id=buyer.id,
            seller_user_id=seller.id,
            final_sale_price_minor=1_000_000,
            buyer_confirmed=True,
            seller_confirmed=True,
            buyer_commission_minor=10_000,
            seller_commission_minor=10_000,
            currency="PKR",
            status="sale_confirmed",
        )
        db.add(transaction)
        db.flush()
        payments = [
            PropertyPayment(
                listing_id=listing.id,
                transaction_id=transaction.id,
                payer_user_id=buyer.id,
                payer_role="buyer",
                payment_type="buyer_commission",
                amount_minor=10_000,
                currency="PKR",
                status="submitted",
                payment_method="bank_transfer",
                payment_reference=f"RACE-{suffix}-BUYER",
            ),
            PropertyPayment(
                listing_id=listing.id,
                transaction_id=transaction.id,
                payer_user_id=seller.id,
                payer_role="seller",
                payment_type="seller_commission",
                amount_minor=10_000,
                currency="PKR",
                status="submitted",
                payment_method="bank_transfer",
                payment_reference=f"RACE-{suffix}-SELLER",
            ),
        ]
        db.add_all(payments)
        db.commit()
        payment_ids = [item.id for item in payments]
        transaction_id = transaction.id

    barrier = Barrier(2)

    def verify_payment(payment_id: str) -> None:
        with SessionLocal() as db:
            payment = db.scalar(
                select(PropertyPayment)
                .where(PropertyPayment.id == payment_id)
                .with_for_update()
            )
            assert payment is not None and payment.status == "submitted"
            payment.status = "verified"
            payment.verified_at = utc_now()
            db.flush()
            # Both payment updates are uncommitted before either settlement check starts.
            barrier.wait(timeout=10)
            _settle_property_commissions_if_complete(db, transaction_id)
            db.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(verify_payment, payment_ids))

    with SessionLocal() as db:
        transaction = db.get(PropertyTransaction, transaction_id)
        assert transaction is not None and transaction.status == "commission_settled"
        verified_count = db.scalar(
            select(__import__("sqlalchemy").func.count(PropertyPayment.id)).where(
                PropertyPayment.transaction_id == transaction_id,
                PropertyPayment.status == "verified",
            )
        )
        assert verified_count == 2


def test_postgres_workforce_profiles_enforce_user_role_uniqueness_and_json_round_trip():
    """The workforce schema must behave consistently on PostgreSQL."""
    from decimal import Decimal

    from sqlalchemy.exc import IntegrityError

    from app.db import SessionLocal
    from app.models import RoleDefinition, User, WorkforceProfile

    suffix = uuid4().hex
    with SessionLocal() as db:
        assert db.get(RoleDefinition, "contractor") is not None
        user = User(
            email=f"postgres-workforce-{suffix}@example.com",
            password_hash="test-hash",
            email_verified=True,
        )
        db.add(user)
        db.flush()
        profile = WorkforceProfile(
            user_id=user.id,
            role_key="contractor",
            full_name="PostgreSQL Workforce",
            specialty="Concrete works",
            skills=["formwork", "estimation"],
            experience_years=Decimal("5.5"),
            city="Lahore",
            country_code="PK",
            available_cities=["Lahore", "Kasur"],
        )
        db.add(profile)
        db.commit()
        user_id = user.id
        profile_id = profile.id

    with SessionLocal() as db:
        stored = db.get(WorkforceProfile, profile_id)
        assert stored is not None
        assert stored.skills == ["formwork", "estimation"]
        assert stored.available_cities == ["Lahore", "Kasur"]
        assert stored.experience_years == Decimal("5.5")
        db.add(
            WorkforceProfile(
                user_id=user_id,
                role_key="contractor",
                full_name="Duplicate Workforce",
                specialty="Duplicate",
                skills=[],
                experience_years=Decimal("1.0"),
                city="Lahore",
                country_code="PK",
                available_cities=[],
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_postgres_workforce_service_payment_active_index_allows_retry_after_rejection():
    """Only one submitted/verified service fee may exist for a request at a time."""
    from app.db import SessionLocal
    from app.models import (
        RoleDefinition,
        User,
        WorkforceProfile,
        WorkforceServicePayment,
        WorkforceServiceRequest,
        utc_now,
    )

    suffix = uuid4().hex
    with SessionLocal() as db:
        assert db.get(RoleDefinition, "contractor") is not None
        client = User(
            email=f"postgres-service-client-{suffix}@example.com",
            password_hash="test-hash",
            email_verified=True,
        )
        provider = User(
            email=f"postgres-service-provider-{suffix}@example.com",
            password_hash="test-hash",
            email_verified=True,
        )
        db.add_all([client, provider])
        db.flush()
        profile = WorkforceProfile(
            user_id=provider.id,
            role_key="contractor",
            full_name="Service Provider",
            specialty="General construction",
            skills=["repair"],
            city="Lahore",
            country_code="PK",
            available_cities=[],
            moderation_status="published",
        )
        db.add(profile)
        db.flush()
        request = WorkforceServiceRequest(
            request_code=f"HJZ-PG-{suffix[:12].upper()}",
            client_user_id=client.id,
            provider_profile_id=profile.id,
            service_type="hire_worker",
            title="PostgreSQL service request",
            details="PostgreSQL partial index regression.",
            city="Lahore",
            country_code="PK",
            currency="PKR",
            client_phone_verified_at=utc_now(),
            client_terms_version="workforce-client-service-v1",
            client_terms_accepted_at=utc_now(),
            platform_fee_minor=5000,
            platform_fee_currency="PKR",
            platform_fee_status="submitted",
        )
        db.add(request)
        db.flush()
        first = WorkforceServicePayment(
            service_request_id=request.id,
            amount_minor=5000,
            currency="PKR",
            status="submitted",
            payment_method="bank_transfer",
            payment_reference=f"PG-{suffix}-ONE",
        )
        db.add(first)
        db.commit()
        request_id = request.id
        first_id = first.id

    with SessionLocal() as db:
        from sqlalchemy.exc import IntegrityError

        duplicate = WorkforceServicePayment(
            service_request_id=request_id,
            amount_minor=5000,
            currency="PKR",
            status="submitted",
            payment_method="bank_transfer",
            payment_reference=f"PG-{suffix}-DUP",
        )
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    with SessionLocal() as db:
        first = db.get(WorkforceServicePayment, first_id)
        assert first is not None
        first.status = "rejected"
        db.commit()
        retry = WorkforceServicePayment(
            service_request_id=request_id,
            amount_minor=5000,
            currency="PKR",
            status="submitted",
            payment_method="cash_deposit",
            payment_reference=f"PG-{suffix}-RETRY",
        )
        db.add(retry)
        db.commit()
        assert retry.status == "submitted"


def test_postgres_workforce_message_rate_limit_serializes_concurrent_senders(
    monkeypatch,
):
    """Two workers sharing one sender cannot both pass a one-message window."""
    import hashlib
    from threading import Barrier

    from fastapi import HTTPException

    from app.core.config import settings
    from app.db import SessionLocal
    from app.models import AuthAttempt, User
    from app.services.workforce_message_limits import record_workforce_message_attempt

    monkeypatch.setattr(settings, "workforce_message_send_limit", 1)
    monkeypatch.setattr(settings, "workforce_message_send_window_minutes", 5)
    suffix = uuid4().hex
    with SessionLocal() as db:
        user = User(
            email=f"postgres-message-limit-{suffix}@example.com",
            password_hash="test-hash",
            email_verified=True,
        )
        db.add(user)
        db.commit()
        user_id = user.id

    barrier = Barrier(2)

    def reserve_once():
        with SessionLocal() as db:
            barrier.wait(timeout=10)
            try:
                record_workforce_message_attempt(db, user_id)
                db.commit()
                return "allowed"
            except HTTPException as exc:
                db.rollback()
                if exc.status_code == 429:
                    return "throttled"
                raise

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: reserve_once(), range(2)))

    assert sorted(outcomes) == ["allowed", "throttled"]
    subject_hash = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    with SessionLocal() as db:
        attempts = db.query(AuthAttempt).filter(
            AuthAttempt.scope == "workforce_message_send",
            AuthAttempt.subject_hash == subject_hash,
        ).count()
    assert attempts == 1



def test_postgres_workforce_message_appeal_schema_has_constraints():
    """The appeal migration must preserve its PostgreSQL keys and allowlists."""
    from sqlalchemy import inspect

    from app.db import SessionLocal

    with SessionLocal() as db:
        inspector = inspect(db.get_bind())
        columns = {
            column["name"]
            for column in inspector.get_columns("workforce_message_appeals")
        }
        unique_constraints = inspector.get_unique_constraints("workforce_message_appeals")
        foreign_keys = inspector.get_foreign_keys("workforce_message_appeals")
        checks = inspector.get_check_constraints("workforce_message_appeals")

    assert {
        "message_id", "appellant_user_id", "reason_code", "status",
        "reviewed_by_user_id", "reviewed_at", "created_at",
    } <= columns
    assert "body" not in columns
    assert any(
        item["name"] == "uq_workforce_message_appeal_message_appellant"
        for item in unique_constraints
    )
    assert len(foreign_keys) == 3
    assert {
        "ck_workforce_message_appeal_reason",
        "ck_workforce_message_appeal_status",
        "ck_workforce_message_appeal_reviewed_at",
    } <= {item["name"] for item in checks}



def test_postgres_construction_labour_material_registers_enforce_tenant_keys_and_append_only():
    from decimal import Decimal
    from sqlalchemy import inspect
    from sqlalchemy.orm import sessionmaker

    from app.models import (
        ConstructionClient, ConstructionLabourEntry, ConstructionMaterialEntry,
        ConstructionProject, Organization, User, utc_now,
    )

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            user = User(email=f"postgres-construction-register-{suffix}@example.com", password_hash="test-hash")
            org_a = Organization(name=f"Construction Register A {suffix[:8]}")
            org_b = Organization(name=f"Construction Register B {suffix[:8]}")
            db.add_all([user, org_a, org_b])
            db.flush()
            client_a = ConstructionClient(
                organization_id=org_a.id, created_by_user_id=user.id, display_name="Register A"
            )
            db.add(client_a)
            db.flush()
            project_a = ConstructionProject(
                organization_id=org_a.id, client_id=client_a.id, created_by_user_id=user.id,
                title="Register project A", work_type="grey_structure", contract_type="labour_material",
                contract_amount_minor=100000, currency="PKR", status="approved",
            )
            db.add(project_a)
            db.flush()
            labour = ConstructionLabourEntry(
                organization_id=org_a.id, project_id=project_a.id, created_by_user_id=user.id,
                worker_name="PostgreSQL test crew", work_date=utc_now().date(), worker_count=2,
                days=Decimal("1.50"), daily_rate_minor=12000, total_amount_minor=36000, currency="PKR",
            )
            material = ConstructionMaterialEntry(
                organization_id=org_a.id, project_id=project_a.id, created_by_user_id=user.id,
                item_name="Cement", quantity=Decimal("1.250"), unit="bag",
                unit_price_minor=500, total_amount_minor=625, entry_date=utc_now().date(), currency="PKR",
            )
            db.add_all([labour, material])
            db.commit()
            labour_id, material_id = labour.id, material.id
            project_a_id, user_id, org_b_id = project_a.id, user.id, org_b.id

        with factory() as db:
            db.add(ConstructionLabourEntry(
                organization_id=org_b_id, project_id=project_a_id, created_by_user_id=user_id,
                worker_name="Cross tenant", work_date=utc_now().date(), worker_count=1,
                days=Decimal("1.00"), daily_rate_minor=10, total_amount_minor=10, currency="PKR",
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
            db.add(ConstructionMaterialEntry(
                organization_id=org_b_id, project_id=project_a_id, created_by_user_id=user_id,
                item_name="Cross tenant", quantity=Decimal("1.000"), unit="bag",
                unit_price_minor=10, total_amount_minor=10, entry_date=utc_now().date(), currency="PKR",
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()

        with pytest.raises(DBAPIError, match="construction_labour_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE construction_labour_entries SET worker_name = 'tampered' WHERE id = :id"),
                    {"id": labour_id},
                )
        with pytest.raises(DBAPIError, match="construction_labour_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM construction_labour_entries WHERE id = :id"),
                    {"id": labour_id},
                )
        with pytest.raises(DBAPIError, match="construction_material_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE construction_material_entries SET item_name = 'tampered' WHERE id = :id"),
                    {"id": material_id},
                )
        with pytest.raises(DBAPIError, match="construction_material_entries are append-only"):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM construction_material_entries WHERE id = :id"),
                    {"id": material_id},
                )

        inspector = inspect(engine)
        for table in ("construction_labour_entries", "construction_material_entries"):
            foreign_keys = inspector.get_foreign_keys(table)
            assert any(
                item["constrained_columns"] == ["project_id", "organization_id"]
                for item in foreign_keys
            )
        with engine.connect() as connection:
            trigger_names = set(connection.execute(text(
                "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal "
                "AND tgrelid IN ('construction_labour_entries'::regclass, "
                "'construction_material_entries'::regclass)"
            )).scalars())
        assert {
            "trg_construction_labour_no_update", "trg_construction_labour_no_delete",
            "trg_construction_material_no_update", "trg_construction_material_no_delete",
        } <= trigger_names
    finally:
        engine.dispose()


def test_customer_engagement_consent_events_are_append_only_on_postgres():
    from app.db import engine

    suffix = uuid4().hex
    user_id, lead_id = str(uuid4()), str(uuid4())
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at) "
                "VALUES (:id, :email, 'test-hash', CURRENT_TIMESTAMP)"
            ),
            {"id": user_id, "email": f"postgres-engagement-{suffix}@example.com"},
        )
        connection.execute(
            text(
                "INSERT INTO customer_engagement_leads (id, user_id, interest_text) "
                "VALUES (:id, :user_id, 'PostgreSQL consent regression')"
            ),
            {"id": lead_id, "user_id": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO customer_engagement_consent_events "
                "(lead_id, user_id, channel, consent, policy_version, source) "
                "VALUES (:lead_id, :user_id, 'marketing', true, 'test-v1', 'test')"
            ),
            {"lead_id": lead_id, "user_id": user_id},
        )

    with pytest.raises(DBAPIError, match="append-only"):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE customer_engagement_consent_events SET consent = false WHERE lead_id = :lead_id"),
                {"lead_id": lead_id},
            )
    with pytest.raises(DBAPIError, match="append-only"):
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM customer_engagement_consent_events WHERE lead_id = :lead_id"),
                {"lead_id": lead_id},
            )
    with engine.connect() as connection:
        assert connection.scalar(
            text("SELECT consent FROM customer_engagement_consent_events WHERE lead_id = :lead_id"),
            {"lead_id": lead_id},
        ) is True


def test_postgres_maintenance_scheduler_advisory_lock_serializes_replicas():
    from sqlalchemy.orm import sessionmaker
    from app.maintenance_scheduler import _scheduler_session_factory

    engine = create_engine(os.environ["DATABASE_URL"])
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    lock_name = f"hijaz-one-maintenance-test:{uuid4().hex}"
    try:
        with _scheduler_session_factory(factory, engine, lock_name=lock_name) as (first_factory, first):
            assert first is True
            with first_factory() as db:
                db.execute(text("SELECT 1"))
            with _scheduler_session_factory(factory, engine, lock_name=lock_name) as (_, second):
                assert second is False
    finally:
        engine.dispose()



def test_postgres_stored_object_registry_enforces_owner_membership_scope():
    from sqlalchemy import inspect
    from sqlalchemy.orm import sessionmaker

    from app.models import Membership, Organization, StoredObject, User

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            owner = User(email=f"stored-object-owner-{suffix}@example.com", password_hash="test-hash")
            outsider = User(email=f"stored-object-outsider-{suffix}@example.com", password_hash="test-hash")
            organization = Organization(name=f"Stored object organization {suffix[:8]}")
            other_organization = Organization(name=f"Other stored object organization {suffix[:8]}")
            db.add_all([owner, outsider, organization, other_organization])
            db.flush()
            db.add(Membership(
                user_id=owner.id, organization_id=organization.id, role="owner"
            ))
            db.flush()
            stored = StoredObject(
                owner_user_id=owner.id,
                organization_id=organization.id,
                object_key=f"v1/{suffix}",
                original_filename="invoice.pdf",
                media_type="application/pdf",
                size_bytes=12,
                sha256="a" * 64,
                scan_status="quarantined",
            )
            db.add(stored)
            db.commit()
            owner_id = owner.id
            outsider_id = outsider.id
            organization_id = organization.id
            other_organization_id = other_organization.id

        with factory() as db:
            db.add(StoredObject(
                owner_user_id=outsider_id,
                organization_id=organization_id,
                object_key=f"v1/{suffix}-outsider",
                original_filename="outsider.pdf",
                media_type="application/pdf",
                size_bytes=12,
                sha256="b" * 64,
                scan_status="quarantined",
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
            db.add(StoredObject(
                owner_user_id=owner_id,
                organization_id=other_organization_id,
                object_key=f"v1/{suffix}-wrong-org",
                original_filename="wrong-org.pdf",
                media_type="application/pdf",
                size_bytes=12,
                sha256="c" * 64,
                scan_status="quarantined",
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()

        inspector = inspect(engine)
        columns = {item["name"] for item in inspector.get_columns("stored_objects")}
        assert {
            "owner_user_id", "organization_id", "object_key", "original_filename",
            "media_type", "size_bytes", "sha256", "scan_status", "deleted_at",
        } <= columns
        foreign_keys = inspector.get_foreign_keys("stored_objects")
        assert any(
            item["constrained_columns"] == ["owner_user_id", "organization_id"]
            and item["referred_table"] == "memberships"
            for item in foreign_keys
        )
        checks = {item["name"] for item in inspector.get_check_constraints("stored_objects")}
        assert {
            "ck_stored_objects_scan_status", "ck_stored_objects_media_type",
            "ck_stored_objects_size", "ck_stored_objects_deleted_at",
        } <= checks
    finally:
        engine.dispose()



def test_postgres_stored_object_attachments_enforce_member_scope_and_resource_allowlist():
    from sqlalchemy.orm import sessionmaker

    from app.models import (
        Membership, Organization, StoredObject, StoredObjectAttachment, User,
    )

    suffix = uuid4().hex
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        with factory() as db:
            owner = User(email=f"attachment-owner-{suffix}@example.com", password_hash="test-hash")
            outsider = User(email=f"attachment-outsider-{suffix}@example.com", password_hash="test-hash")
            organization = Organization(name=f"Attachment organization {suffix[:8]}")
            db.add_all([owner, outsider, organization])
            db.flush()
            db.add(Membership(
                user_id=owner.id, organization_id=organization.id, role="owner"
            ))
            db.flush()
            stored = StoredObject(
                owner_user_id=owner.id,
                organization_id=organization.id,
                object_key=f"v1/{suffix}-attachment",
                original_filename="project-plan.pdf",
                media_type="application/pdf",
                size_bytes=12,
                sha256="a" * 64,
                scan_status="clean",
            )
            db.add(stored)
            db.flush()
            attachment = StoredObjectAttachment(
                object_id=stored.id,
                organization_id=organization.id,
                resource_type="construction_project",
                resource_id=str(uuid4()),
                attached_by_user_id=owner.id,
            )
            db.add(attachment)
            db.commit()

            db.add(StoredObjectAttachment(
                object_id=stored.id,
                organization_id=organization.id,
                resource_type="construction_project",
                resource_id=str(uuid4()),
                attached_by_user_id=outsider.id,
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()

            db.add(StoredObjectAttachment(
                object_id=stored.id,
                organization_id=organization.id,
                resource_type="property_listing",
                resource_id=str(uuid4()),
                attached_by_user_id=owner.id,
            ))
            with pytest.raises(DBAPIError):
                db.flush()
            db.rollback()
    finally:
        engine.dispose()
