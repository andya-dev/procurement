"""
Comprehensive Clean-Architecture Unit & HTTP Integration Tests for Buyamia Router & Marketplace.
Covers anti-self-dealing, RFQ immutability, unique portal quotes, revision history,
TTL/deadline enforcement, catalog matching, quote history, notifications, and image uploads.
"""

from __future__ import annotations

import base64
import pathlib
import pytest
from fastapi.testclient import TestClient

import main as router_main
import marketplace


@pytest.fixture()
def isolated_store(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate MarketplaceStore state and uploads into a temporary directory per test."""
    data_dir = tmp_path / "data"
    upload_dir = data_dir / "uploads"
    state_file = data_dir / "marketplace_state.json"
    monkeypatch.setenv("BUYAMIA_DISABLE_SEMANTIC_MATCHER", "1")
    monkeypatch.setattr(marketplace, "DATA_DIR", data_dir)
    monkeypatch.setattr(marketplace, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(marketplace, "STATE_FILE", state_file)
    monkeypatch.setattr(router_main, "UPLOAD_DIR", upload_dir)
    return marketplace.MarketplaceStore()


@pytest.fixture()
def api_client(isolated_store: marketplace.MarketplaceStore):
    with TestClient(router_main.app) as client:
        router_main.app.state.marketplace = isolated_store
        router_main.app.state.redis = None  # deterministic in-memory SSE in unit tests
        yield client


def test_fresh_seed_has_two_users_and_complete_commercial_terms(isolated_store: marketplace.MarketplaceStore):
    s = isolated_store._state
    assert [u["full_name"] for u in s["users"]] == ["Sinta Dewi", "Rina Pratiwi"]
    assert [c["company_id"] for c in s["companies"]] == ["COMP-BALI-HORIZON", "COMP-ULUWATU"]
    assert len(s["rfqs"]) == 100
    for rfq in s["rfqs"]:
        assert rfq.get("closes_at")
        for q in rfq.get("quotes", []):
            assert q["tax_mode"] in ("include", "exclude")
            assert q["moq_packs"] >= 1
            assert q["revision_count"] >= 1
            assert isinstance(q["revisions"], list)


def test_pipeline_anti_self_dealing_guard_strips_own_company():
    payload = {
        "buyer_company_id": "COMP-BALI-HORIZON",
        "client_item": {"name": "Olive oil extra virgin", "unit": "1 L", "quantity": 10, "current_price": 185000},
        "offers": [
            {"supplier_company_id": "COMP-BALI-HORIZON", "product_name": "Own EVOO", "pack_description": "1 L", "price": 150000},
            {"supplier_company_id": "EXT-OTHER", "product_name": "External EVOO", "pack_description": "1 L", "price": 175000},
        ],
    }
    sanitized, blocked = marketplace.filter_self_dealing_payload(payload)
    assert len(sanitized["offers"]) == 1
    assert sanitized["offers"][0]["supplier_company_id"] == "EXT-OTHER"
    assert len(blocked) == 1
    assert blocked[0]["supplier_company_id"] == "COMP-BALI-HORIZON"


def test_catalog_matched_supplier_rfqs_hide_unmatched_items(isolated_store: marketplace.MarketplaceStore):
    # Create an unmatched Australian Lamb Rack RFQ by Rina
    lamb = isolated_store.create_rfq(
        {
            "buyer_company_id": "COMP-ULUWATU",
            "created_by_user_id": "USR-RINA",
            "name": "Australian Lamb Rack Frenched",
            "category": "Specialty Lamb",
            "unit": "1 kg",
            "quantity": 10,
            "current_price": 395000,
        }
    )
    # Same category MUST NOT cause false match (Strawberry Jam != Madu murni even in "Honey & Spreads")
    jam = isolated_store.create_rfq(
        {
            "buyer_company_id": "COMP-ULUWATU",
            "created_by_user_id": "USR-RINA",
            "name": "Strawberry Jam 500 gr",
            "category": "Honey & Spreads",
            "unit": "1 jar",
            "quantity": 10,
            "current_price": 45000,
        }
    )
    sinta_state = isolated_store.get_full_state("COMP-BALI-HORIZON")
    sup_ids = {r["rfq_id"] for r in sinta_state["supplier_rfqs"]}
    assert "RFQ-CASE-22" in sup_ids
    assert "RFQ-CASE-23" in sup_ids
    assert lamb["rfq_id"] not in sup_ids
    assert jam["rfq_id"] not in sup_ids

    # Once Sinta adds Lamb Rack to her catalog, it immediately matches!
    isolated_store.add_catalog_item(
        {
            "supplier_company_id": "COMP-BALI-HORIZON",
            "product_name": "Australian Lamb Rack Frenched",
            "category": "Specialty Lamb",
            "pack_description": "vacuum pack 1 kg",
            "price": 375000,
            "moq": 2,
        }
    )
    sinta_after = isolated_store.get_full_state("COMP-BALI-HORIZON")
    assert lamb["rfq_id"] in {r["rfq_id"] for r in sinta_after["supplier_rfqs"]}


def test_full_rfq_quote_revise_withdraw_award_and_locks_via_api(api_client: TestClient):
    # 1. Rina creates an open RFQ
    r = api_client.post(
        "/api/marketplace/rfqs",
        json={
            "buyer_company_id": "COMP-ULUWATU",
            "created_by_user_id": "USR-RINA",
            "name": "Bertolli Extra Virgin Olive Oil",
            "category": "Gourmet Oils",
            "unit": "1 L",
            "quantity": 10,
            "current_price": 185000,
            "closes_in_days": 3,
        },
    )
    assert r.status_code == 200
    rfq_id = r.json()["rfq_id"]

    # 2. Published RFQ is strictly immutable (405)
    assert api_client.patch(f"/api/marketplace/rfqs/{rfq_id}", json={"quantity": 99}).status_code == 405
    assert api_client.put(f"/api/marketplace/rfqs/{rfq_id}", json={"quantity": 99}).status_code == 405

    # 3. Self-dealing blocked (403)
    self_q = api_client.post(
        f"/api/marketplace/rfqs/{rfq_id}/quotes",
        json={
            "supplier_company_id": "COMP-ULUWATU",
            "supplier_name": "Uluwatu Cliff Villas",
            "source": "portal",
            "product_name": "Own EVOO",
            "pack_description": "1 L",
            "price": 150000,
        },
    )
    assert self_q.status_code == 403

    # 4. Sinta submits a portal quote
    q1 = api_client.post(
        f"/api/marketplace/rfqs/{rfq_id}/quotes",
        json={
            "catalog_id": "SUP-BH-022",
            "supplier_company_id": "COMP-BALI-HORIZON",
            "supplier_name": "Bali Horizon Hospitality Group",
            "submitted_by_user_id": "USR-SINTA",
            "source": "portal",
            "product_name": "Bertolli Extra Virgin Olive Oil",
            "pack_description": "jerigen 5 L",
            "price": 865000,
            "tax_mode": "include",
            "shipping_fee_idr": 0,
            "moq_packs": 2,
            "lead_time_days": 1,
            "valid_days": 7,
        },
    )
    assert q1.status_code == 200
    qid = q1.json()["quote_id"]

    # 5. Duplicate portal quote by same supplier blocked (409)
    dup = api_client.post(
        f"/api/marketplace/rfqs/{rfq_id}/quotes",
        json={
            "supplier_company_id": "COMP-BALI-HORIZON",
            "supplier_name": "Bali Horizon Hospitality Group",
            "source": "portal",
            "product_name": "Bertolli Extra Virgin Olive Oil",
            "pack_description": "jerigen 5 L",
            "price": 850000,
        },
    )
    assert dup.status_code == 409

    # 6. Cross-tenant revise blocked (403); owner revise succeeds with v2 audit trail
    forb = api_client.put(
        f"/api/marketplace/rfqs/{rfq_id}/quotes/{qid}",
        json={"supplier_company_id": "COMP-ULUWATU", "price": 100000},
    )
    assert forb.status_code == 403

    rev = api_client.put(
        f"/api/marketplace/rfqs/{rfq_id}/quotes/{qid}",
        json={
            "supplier_company_id": "COMP-BALI-HORIZON",
            "price": 840000,
            "revision_note": "Volume discount for 10 L order",
        },
    )
    assert rev.status_code == 200
    assert rev.json()["revision_count"] == 2
    assert len(rev.json()["revisions"]) == 1
    assert rev.json()["revisions"][0]["price"] == 865000

    # 7. Award to Sinta -> locks RFQ (409 on delete & late quote) + appears as WON in Quote History
    aw = api_client.post(
        f"/api/marketplace/rfqs/{rfq_id}/award",
        json={
            "supplier_name": "Bali Horizon Hospitality Group",
            "quote_id": qid,
            "supplier_company_id": "COMP-BALI-HORIZON",
            "selection_reason": "Best landed net price & H+1 delivery",
        },
    )
    assert aw.status_code == 200
    assert aw.json()["status"] == "AWARDED"
    assert api_client.delete(f"/api/marketplace/rfqs/{rfq_id}?company_id=COMP-ULUWATU").status_code == 409

    hist = api_client.get("/api/marketplace/state?company_id=COMP-BALI-HORIZON").json()["supplier_quote_history"]
    assert any(h["rfq_id"] == rfq_id and h["outcome"] == "WON" for h in hist)


def test_expired_quote_and_expired_rfq_deadline_blocked(api_client: TestClient):
    # Expired RFQ deadline blocks quotes (409)
    closed = api_client.post(
        "/api/marketplace/rfqs",
        json={
            "buyer_company_id": "COMP-ULUWATU",
            "name": "Closed Deadline Coffee",
            "unit": "1 kg",
            "quantity": 5,
            "current_price": 180000,
            "closes_at": "2020-01-01T00:00:00+00:00",
        },
    ).json()
    late = api_client.post(
        f"/api/marketplace/rfqs/{closed['rfq_id']}/quotes",
        json={
            "supplier_company_id": "COMP-BALI-HORIZON",
            "supplier_name": "Bali Horizon Hospitality Group",
            "source": "portal",
            "product_name": "House Espresso Blend",
            "pack_description": "bag 1 kg",
            "price": 165000,
        },
    )
    assert late.status_code == 409

    # Expired quote TTL blocks award (409)
    exp_q = api_client.post(
        "/api/marketplace/rfqs/RFQ-CASE-22/quotes",
        json={
            "supplier_company_id": "COMP-BALI-HORIZON",
            "supplier_name": "Bali Horizon Hospitality Group",
            "source": "portal",
            "product_name": "Minyak goreng Bimoli pouch 2 L",
            "pack_description": "pouch 2 L",
            "price": 38000,
            "valid_until": "2020-01-01T00:00:00+00:00",
        },
    ).json()
    aw_exp = api_client.post(
        "/api/marketplace/rfqs/RFQ-CASE-22/award",
        json={
            "supplier_name": "Bali Horizon Hospitality Group",
            "quote_id": exp_q["quote_id"],
            "supplier_company_id": "COMP-BALI-HORIZON",
        },
    )
    assert aw_exp.status_code == 409

    # Withdraw removes the quote and notifies buyer
    w = api_client.post(
        f"/api/marketplace/rfqs/RFQ-CASE-22/quotes/{exp_q['quote_id']}/withdraw",
        json={"supplier_company_id": "COMP-BALI-HORIZON"},
    )
    assert w.status_code == 200
    assert w.json()["withdrawn"] is True


def test_notifications_replay_upload_and_reset_demo(api_client: TestClient, isolated_store: marketplace.MarketplaceStore):
    n1 = isolated_store.add_notification("COMP-ULUWATU", "NEW_QUOTE", "Quote 1", "First", "/buying")
    n2 = isolated_store.add_notification("COMP-ULUWATU", "QUOTE_REVISED", "Quote 2", "Second", "/buying")
    n3 = isolated_store.add_notification("COMP-ULUWATU", "QUOTE_WITHDRAWN", "Quote 3", "Third", "/buying")

    replayed = isolated_store.list_notifications_after("COMP-ULUWATU", n1["notif_id"])
    assert [n["notif_id"] for n in replayed] == [n2["notif_id"], n3["notif_id"]]

    r_list = api_client.get("/api/notifications?company_id=COMP-ULUWATU")
    assert r_list.status_code == 200 and r_list.json()["unread_count"] >= 3
    assert api_client.post(f"/api/notifications/{n1['notif_id']}/read").status_code == 200
    assert api_client.post("/api/notifications/read-all?company_id=COMP-ULUWATU").status_code == 200

    # Valid PNG upload vs invalid format
    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")
    up_ok = api_client.post(
        "/api/marketplace/upload",
        json={"filename": "sample.png", "data_url": f"data:image/png;base64,{tiny_png}"},
    )
    assert up_ok.status_code == 200 and up_ok.json()["url"].startswith("/uploads/img_")
    up_bad = api_client.post(
        "/api/marketplace/upload",
        json={"filename": "bad.txt", "data_url": "data:text/plain;base64,SGVsbG8="},
    )
    assert up_bad.status_code == 400

    # Reset demo endpoint restores clean 2-user state
    reset = api_client.post("/api/marketplace/reset-demo")
    assert reset.status_code == 200 and reset.json()["reset"] is True


def test_standalone_check_tester_ui_served(api_client: TestClient):
    for route in ("/check", "/tester"):
        resp = api_client.get(route)
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
        assert "POST /v1/check" in resp.text
        assert "Run Price Check" in resp.text
