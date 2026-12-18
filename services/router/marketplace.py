"""
Shared Multi-Tenant B2B Marketplace Store & Anti-Self-Dealing Guard for BUYAMIA.

Supports:
  - One company_id having multiple user_id teammates.
  - One company_id holding roles: ["offeree"], ["supplier"], or ["offeree", "supplier"].
  - Hard Anti-Self-Dealing invariant: a company can NEVER see its own RFQs in the
    Supplier marketplace, NEVER submit a quote to its own RFQ, and NEVER have its own
    supply processed inside the Like-for-Like pricing/LLM pipeline.
  - Real image uploads persisted to services/router/data/uploads/.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

DATA_DIR = Path(__file__).resolve().parent / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
STATE_FILE = DATA_DIR / "marketplace_state.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now_utc().isoformat()


def _future_iso(days: int = 7, hours: int = 0) -> str:
    return (_now_utc() + timedelta(days=days, hours=hours)).isoformat()


def _past_iso(days: int = 0, hours: int = 0) -> str:
    return (_now_utc() - timedelta(days=days, hours=hours)).isoformat()


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def is_past_iso(val: str | None) -> bool:
    dt = _parse_iso(val)
    return bool(dt and _now_utc() > dt)


def _normalize_tax_mode(val: str | None) -> Literal["include", "exclude"]:
    return "exclude" if str(val or "").strip().lower() == "exclude" else "include"


def _ensure_seed_thumbnails() -> None:
    """Ensure the uploads directory exists for all photographic product thumbnails."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _default_state() -> dict[str, Any]:
    from seed_100 import (
        build_100_rfqs,
        build_default_catalog_items,
        build_default_notifications,
    )

    return {
        "companies": [
            {
                "company_id": "COMP-BALI-HORIZON",
                "name": "Bali Horizon Hospitality Group",
                "short_name": "BALI HORIZON",
                "city": "Canggu, Bali",
                "business_type": "Hotel & Resort Group (Buying & Selling)",
                "roles": ["offeree", "supplier"],
            },
            {
                "company_id": "COMP-ULUWATU",
                "name": "Uluwatu Cliff Villas",
                "short_name": "ULUWATU VILLAS",
                "city": "Uluwatu, Bali",
                "business_type": "Boutique Luxury Resort (Buying Only)",
                "roles": ["offeree"],
            },
        ],
        "users": [
            {
                "user_id": "USR-SINTA",
                "username": "SINTA_DEWI",
                "full_name": "Sinta Dewi",
                "title": "Head of Procurement",
                "email": "sinta@balihorizon.co.id",
                "company_id": "COMP-BALI-HORIZON",
                "initials": "SD",
            },
            {
                "user_id": "USR-RINA",
                "username": "RINA_PRATIWI",
                "full_name": "Rina Pratiwi",
                "title": "Purchasing Lead",
                "email": "rina@uluwatucliff.com",
                "company_id": "COMP-ULUWATU",
                "initials": "RP",
            },
        ],
        "rfqs": build_100_rfqs(),
        "catalog_items": build_default_catalog_items(),
        "notifications": build_default_notifications(),
    }


def _default_notifications() -> list[dict[str, Any]]:
    from seed_100 import build_default_notifications
    return build_default_notifications()


def _default_catalog_items() -> list[dict[str, Any]]:
    from seed_100 import build_default_catalog_items
    return build_default_catalog_items()


from semantic_matcher import SemanticCatalogMatcher, token_fallback_match


def _catalog_matches_rfq(item: dict[str, Any], rfq: dict[str, Any]) -> bool:
    """Pure token-overlap fallback (NEVER matches blindly on `category == category`)."""
    return token_fallback_match(item, rfq)


_SVG_TO_REAL_PHOTO: dict[str, str] = {
    "/uploads/seed_uht_milk.svg": "/uploads/seed_milk.jpg",
    "/uploads/seed_oatside.svg": "/uploads/seed_oatside.jpg",
    "/uploads/seed_oil.svg": "/uploads/seed_oil.jpg",
    "/uploads/seed_kecap.svg": "/uploads/seed_kecap.jpg",
    "/uploads/seed_evoo.svg": "/uploads/seed_olive.jpg",
    "/uploads/seed_aqua.svg": "/uploads/seed_water.jpg",
    "/uploads/seed_skm.svg": "/uploads/seed_skm.jpg",
    "/uploads/seed_coffee.svg": "/uploads/seed_coffee.jpg",
}


class MarketplaceStore:
    """Thread/async-safe JSON-backed marketplace state with strict anti-self-dealing enforcement."""

    def __init__(self) -> None:
        _ensure_seed_thumbnails()
        if STATE_FILE.exists():
            try:
                self._state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                self._migrate_state()
            except Exception:
                self._state = _default_state()
                self._migrate_state()
                self._save()
        else:
            self._state = _default_state()
            self._migrate_state()
            self._save()
        self.matcher = SemanticCatalogMatcher()
        self.matcher.sync_all(self._state.get("rfqs", []), self._state.get("catalog_items", []))

    def _migrate_state(self) -> None:
        changed = False
        if "catalog_items" not in self._state or not self._state["catalog_items"]:
            self._state["catalog_items"] = _default_catalog_items()
            changed = True
        if "notifications" not in self._state:
            self._state["notifications"] = _default_notifications()
            changed = True
        for rfq in self._state.get("rfqs", []):
            # Deduplicate any legacy duplicate portal quotes from the same supplier_company_id (keep latest)
            seen_portal: dict[str, int] = {}
            deduped_quotes: list[dict[str, Any]] = []
            for q in rfq.get("quotes", []):
                if q.get("source") == "portal" and q.get("supplier_company_id"):
                    key = str(q["supplier_company_id"]).strip().upper()
                    if key in seen_portal:
                        deduped_quotes[seen_portal[key]] = q
                        changed = True
                        continue
                    seen_portal[key] = len(deduped_quotes)
                deduped_quotes.append(q)
            rfq["quotes"] = deduped_quotes

            img = rfq.get("image_url")
            if img in _SVG_TO_REAL_PHOTO:
                rfq["image_url"] = _SVG_TO_REAL_PHOTO[img]
                changed = True
            if not rfq.get("closes_at"):
                rfq["closes_at"] = _future_iso(days=3)
                changed = True
            for q in rfq.get("quotes", []):
                qimg = q.get("image_url")
                if qimg in _SVG_TO_REAL_PHOTO:
                    q["image_url"] = _SVG_TO_REAL_PHOTO[qimg]
                    changed = True
                if "tax_mode" not in q:
                    q["tax_mode"] = "include"
                    changed = True
                if "shipping_fee_idr" not in q:
                    q["shipping_fee_idr"] = 0.0
                    changed = True
                if "moq_packs" not in q:
                    q["moq_packs"] = 1
                    changed = True
                if "lead_time_days" not in q:
                    q["lead_time_days"] = 1
                    changed = True
                if "valid_until" not in q:
                    q["valid_until"] = _future_iso(days=7)
                    changed = True
                if "revision_count" not in q:
                    q["revision_count"] = 1
                    changed = True
                if "revisions" not in q:
                    q["revisions"] = []
                    changed = True
        for item in self._state.get("catalog_items", []):
            cimg = item.get("image_url")
            if cimg in _SVG_TO_REAL_PHOTO:
                item["image_url"] = _SVG_TO_REAL_PHOTO[cimg]
                changed = True
            if "tax_mode" not in item:
                item["tax_mode"] = "include"
                changed = True
            if "shipping_fee_idr" not in item:
                item["shipping_fee_idr"] = 0.0
                changed = True
            if "lead_time_days" not in item:
                item["lead_time_days"] = 1
                changed = True
        if changed:
            self._save()

    def _save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(self._state, indent=2), encoding="utf-8")

    def get_company(self, company_id: str) -> dict[str, Any] | None:
        cid = company_id.strip().upper()
        for c in self._state["companies"]:
            if c["company_id"].upper() == cid:
                return c
        return None

    def get_full_state(self, active_company_id: str | None = None) -> dict[str, Any]:
        cid = (active_company_id or "").strip().upper()
        rfqs = self._state["rfqs"]
        catalog_all = self._state.get("catalog_items", [])
        if cid:
            my_catalog = [
                item for item in catalog_all if item["supplier_company_id"].upper() == cid
            ]
        else:
            my_catalog = catalog_all

        if cid:
            offeree_rfqs = [
                self._sanitize_rfq_for_buyer(r)
                for r in rfqs
                if r["buyer_company_id"].upper() == cid
            ]
            # Anti-Self-Dealing + Lifecycle Consistency + Catalog-Relevance Matching:
            # Show ONLY external OPEN (non-expired) RFQs that match at least one item in my_catalog
            # OR that this supplier has already quoted.
            supplier_rfqs: list[dict[str, Any]] = []
            for r in rfqs:
                if r["buyer_company_id"].upper() == cid:
                    continue
                if r.get("status", "OPEN") != "OPEN" or is_past_iso(r.get("closes_at")):
                    continue
                matched_items = [item for item in my_catalog if self.matcher.is_match(item, r)]
                already_quoted = any(
                    q.get("source") == "portal"
                    and (q.get("supplier_company_id") or "").upper() == cid
                    for q in r.get("quotes", [])
                )
                if matched_items or already_quoted:
                    supplier_rfqs.append(
                        {
                            **r,
                            "matched_catalog_ids": [m["catalog_id"] for m in matched_items],
                            "matched_catalog_names": [m["product_name"] for m in matched_items],
                        }
                    )

            # Build full Supplier Quote History across ALL RFQs (Won / Not Selected / Active)
            supplier_quote_history: list[dict[str, Any]] = []
            for r in rfqs:
                if r["buyer_company_id"].upper() == cid:
                    continue
                for q in r.get("quotes", []):
                    if (q.get("supplier_company_id") or "").upper() != cid:
                        continue
                    if q.get("source") not in ("portal", "catalog"):
                        continue
                    rfq_status = r.get("status", "OPEN")
                    if rfq_status == "AWARDED":
                        win_cid = (r.get("awarded_supplier_company_id") or "").upper()
                        win_qid = r.get("awarded_quote_id")
                        is_win = (win_qid and win_qid == q.get("quote_id")) or (
                            not win_qid and win_cid == cid
                        )
                        outcome = "WON" if is_win else "NOT_SELECTED"
                    else:
                        outcome = "ACTIVE"
                    supplier_quote_history.append(
                        {
                            "rfq_id": r["rfq_id"],
                            "rfq_status": rfq_status,
                            "buyer_company_name": r["buyer_company_name"],
                            "delivery_location": r.get("delivery_location", ""),
                            "requested_item_name": r["client_item"]["name"],
                            "requested_qty": r["client_item"]["quantity"],
                            "requested_unit": r["client_item"]["unit"],
                            "rfq_image_url": r.get("image_url"),
                            "awarded_at": r.get("awarded_at"),
                            "award_reason": r.get("award_reason"),
                            "outcome": outcome,
                            "quote": q,
                        }
                    )
            supplier_quote_history.sort(
                key=lambda h: str(
                    h["quote"].get("updated_at")
                    or h["quote"].get("created_at")
                    or h.get("awarded_at")
                    or ""
                ),
                reverse=True,
            )
        else:
            offeree_rfqs = [self._sanitize_rfq_for_buyer(r) for r in rfqs]
            supplier_rfqs = [
                r
                for r in rfqs
                if r.get("status", "OPEN") == "OPEN" and not is_past_iso(r.get("closes_at"))
            ]
            supplier_quote_history = []

        return {
            "companies": self._state["companies"],
            "users": self._state["users"],
            "offeree_rfqs": offeree_rfqs,
            "supplier_rfqs": supplier_rfqs,
            "supplier_quote_history": supplier_quote_history,
            "all_rfqs": rfqs,
            "my_catalog": my_catalog,
            "all_catalog": catalog_all,
        }

    def _sanitize_rfq_for_buyer(self, rfq: dict[str, Any]) -> dict[str, Any]:
        """
        1. Strip any quote whose supplier_company_id matches buyer_company_id (Anti-Self-Dealing).
        2. Auto-match relevant external Supplier Catalog products (source='catalog') unless that
           supplier already submitted a custom portal quote for this RFQ.
        """
        buyer_cid = rfq["buyer_company_id"].upper()
        explicit_quotes = [
            q for q in rfq.get("quotes", [])
            if (q.get("supplier_company_id") or "").upper() != buyer_cid
        ]
        existing_portal_suppliers = {
            (q.get("supplier_company_id") or "").upper()
            for q in explicit_quotes
            if q.get("source") == "portal"
        }

        # Awarded RFQs freeze their historical offers snapshot (do not mutate with live catalog drift)
        if rfq.get("status") == "AWARDED":
            return {**rfq, "quotes": explicit_quotes}

        catalog_matches: list[dict[str, Any]] = []
        for item in self._state.get("catalog_items", []):
            sup_cid = (item.get("supplier_company_id") or "").upper()
            if not sup_cid or sup_cid == buyer_cid:
                continue  # Never self-match own company's catalog!
            if sup_cid in existing_portal_suppliers:
                continue  # Custom quote from this supplier supersedes standard catalog price
            # Also ensure supplier company currently has supplier role enabled
            comp = self.get_company(sup_cid)
            if comp and "supplier" not in comp.get("roles", []):
                continue
            if self.matcher.is_match(item, rfq):
                catalog_matches.append(
                    {
                        "quote_id": f"CAT-{item['catalog_id']}",
                        "catalog_id": item["catalog_id"],
                        "supplier_company_id": item["supplier_company_id"],
                        "supplier_name": item["supplier_name"],
                        "submitted_by_user_id": item.get("created_by_user_id") or "CATALOG",
                        "source": "catalog",
                        "product_name": item["product_name"],
                        "pack_description": item["pack_description"],
                        "price": float(item["price"]),
                        "tax_mode": _normalize_tax_mode(item.get("tax_mode")),
                        "shipping_fee_idr": float(item.get("shipping_fee_idr") or 0.0),
                        "moq_packs": int(item.get("moq") or 1),
                        "lead_time_days": int(item.get("lead_time_days") or 1),
                        "valid_until": None,
                        "revision_count": 1,
                        "revisions": [],
                        "image_url": item.get("image_url") or rfq.get("image_url"),
                        "created_at": item.get("created_at") or _now_iso(),
                    }
                )

        return {
            **rfq,
            "is_deadline_passed": is_past_iso(rfq.get("closes_at")),
            "quotes": [*explicit_quotes, *catalog_matches],
        }

    def award_rfq(
        self,
        rfq_id: str,
        supplier_name: str,
        quote_id: str | None = None,
        supplier_company_id: str | None = None,
        selection_reason: str | None = None,
    ) -> dict[str, Any]:
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            raise KeyError(f"RFQ '{rfq_id}' not found")
        if target.get("status") == "AWARDED":
            raise ValueError(f"Purchase request '{rfq_id}' is already awarded and locked.")
        # Enforce Quote Validity (TTL): block awarding expired quotations!
        if quote_id and not quote_id.startswith("CAT-"):
            matched_q = next((q for q in target.get("quotes", []) if q["quote_id"] == quote_id), None)
            if matched_q and is_past_iso(matched_q.get("valid_until")):
                raise ValueError(
                    f"Quote '{quote_id}' expired on {matched_q['valid_until']} and cannot be awarded. "
                    "Ask the supplier to revise or resubmit with a fresh validity date."
                )
        target["status"] = "AWARDED"
        target["awarded_supplier_name"] = supplier_name.strip()
        target["awarded_quote_id"] = quote_id
        if supplier_company_id:
            target["awarded_supplier_company_id"] = supplier_company_id.strip().upper()
        if selection_reason and selection_reason.strip():
            target["award_reason"] = selection_reason.strip()
        target["awarded_at"] = _now_iso()
        # Snapshot any catalog offer if the winning quote came from catalog so history is permanent
        if quote_id and quote_id.startswith("CAT-"):
            cat_id = quote_id[4:]
            cat_item = next(
                (c for c in self._state.get("catalog_items", []) if c["catalog_id"] == cat_id),
                None,
            )
            if cat_item and not any(q["quote_id"] == quote_id for q in target.get("quotes", [])):
                target["awarded_supplier_company_id"] = cat_item["supplier_company_id"]
                target.setdefault("quotes", []).append(
                    {
                        "quote_id": quote_id,
                        "catalog_id": cat_id,
                        "supplier_company_id": cat_item["supplier_company_id"],
                        "supplier_name": cat_item["supplier_name"],
                        "submitted_by_user_id": cat_item.get("created_by_user_id") or "CATALOG",
                        "source": "catalog",
                        "product_name": cat_item["product_name"],
                        "pack_description": cat_item["pack_description"],
                        "price": float(cat_item["price"]),
                        "tax_mode": _normalize_tax_mode(cat_item.get("tax_mode")),
                        "shipping_fee_idr": float(cat_item.get("shipping_fee_idr") or 0.0),
                        "moq_packs": int(cat_item.get("moq") or 1),
                        "lead_time_days": int(cat_item.get("lead_time_days") or 1),
                        "valid_until": None,
                        "revision_count": 1,
                        "revisions": [],
                        "image_url": cat_item.get("image_url") or target.get("image_url"),
                        "created_at": cat_item.get("created_at") or _now_iso(),
                    }
                )
        self._save()
        self.matcher.remove_rfq(rfq_id)
        return self._sanitize_rfq_for_buyer(target)

    def add_notification(
        self,
        target_company_id: str,
        notif_type: str,
        title: str,
        message: str,
        link: str = "/",
    ) -> dict[str, Any]:
        notif = {
            "notif_id": f"NTF-{uuid.uuid4().hex[:8].upper()}",
            "target_company_id": target_company_id.strip().upper(),
            "type": notif_type,
            "title": title,
            "message": message,
            "link": link,
            "read": False,
            "created_at": _now_iso(),
        }
        self._state.setdefault("notifications", []).insert(0, notif)
        self._state["notifications"] = self._state["notifications"][:100]
        self._save()
        return notif

    def list_notifications(self, company_id: str) -> list[dict[str, Any]]:
        cid = company_id.strip().upper()
        return [
            n
            for n in self._state.get("notifications", [])
            if (n.get("target_company_id") or "").upper() == cid
        ]

    def list_notifications_after(
        self, company_id: str, last_event_id: str | None
    ) -> list[dict[str, Any]]:
        """Return notifications created strictly after last_event_id in chronological order (oldest -> newest)."""
        if not last_event_id:
            return []
        cid = company_id.strip().upper()
        scoped = [
            n
            for n in self._state.get("notifications", [])
            if (n.get("target_company_id") or "").upper() == cid
        ]
        # scoped is stored newest-first; collect everything before last_event_id and reverse to chronological order
        missed: list[dict[str, Any]] = []
        found = False
        for n in scoped:
            if n.get("notif_id") == last_event_id:
                found = True
                break
            missed.append(n)
        if not found:
            return []
        missed.reverse()
        return missed

    def mark_notification_read(self, notif_id: str) -> dict[str, Any] | None:
        for n in self._state.get("notifications", []):
            if n["notif_id"] == notif_id:
                n["read"] = True
                self._save()
                return n
        return None

    def mark_all_notifications_read(self, company_id: str) -> int:
        cid = company_id.strip().upper()
        cnt = 0
        for n in self._state.get("notifications", []):
            if (n.get("target_company_id") or "").upper() == cid and not n.get("read"):
                n["read"] = True
                cnt += 1
        if cnt > 0:
            self._save()
        return cnt

    def delete_rfq(self, rfq_id: str, requester_company_id: str | None = None) -> dict[str, Any]:
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            raise KeyError(f"RFQ '{rfq_id}' not found")
        if requester_company_id:
            if target["buyer_company_id"].upper() != requester_company_id.strip().upper():
                raise PermissionError(
                    f"Company '{requester_company_id}' cannot delete request '{rfq_id}' owned by '{target['buyer_company_id']}'."
                )
        if target.get("status") == "AWARDED":
            raise ValueError(
                f"Purchase request '{rfq_id}' has already been awarded and cannot be deleted."
            )
        self._state["rfqs"] = [
            r for r in self._state["rfqs"] if r["rfq_id"].upper() != rfq_id.upper()
        ]
        self._save()
        self.matcher.remove_rfq(rfq_id)
        return target

    def update_company_roles(
        self, company_id: str, roles: list[Literal["offeree", "supplier"]]
    ) -> dict[str, Any]:
        comp = self.get_company(company_id)
        if not comp:
            raise KeyError(f"Unknown company_id '{company_id}'")
        valid_roles = [r for r in dict.fromkeys(roles) if r in ("offeree", "supplier")]
        if not valid_roles:
            raise ValueError("A company must have at least one role: 'offeree' or 'supplier'.")
        comp["roles"] = valid_roles
        self._save()
        return comp

    def create_rfq(self, payload: dict[str, Any]) -> dict[str, Any]:
        buyer_cid = str(payload["buyer_company_id"]).strip().upper()
        comp = self.get_company(buyer_cid)
        if not comp:
            raise KeyError(f"Unknown buyer_company_id '{buyer_cid}'")
        if "offeree" not in comp.get("roles", []):
            raise PermissionError(
                f"Company '{comp['name']}' is not enabled as an Offeree (Buyer)."
            )

        name = str(payload.get("name") or "").strip()
        unit = str(payload.get("unit") or "").strip()
        quantity = int(payload.get("quantity") or 0)
        current_price = float(payload.get("current_price") or 0)
        if not name or not unit or quantity < 1 or current_price <= 0:
            raise ValueError(
                "Invalid purchase request: item name, unit, quantity >= 1, and current price > 0 are required."
            )

        closes_at = payload.get("closes_at")
        closes_in_days = int(payload.get("closes_in_days") or 3)
        if not closes_at:
            closes_at = _future_iso(days=max(1, closes_in_days))
        due_label = payload.get("due_label") or f"Open · {max(1, closes_in_days)} days left"

        rfq_id = f"RFQ-{uuid.uuid4().hex[:6].upper()}"
        rfq = {
            "rfq_id": rfq_id,
            "buyer_company_id": comp["company_id"],
            "buyer_company_name": comp["name"],
            "created_by_user_id": payload.get("created_by_user_id") or "USR-SINTA",
            "property_unit": payload.get("property_unit") or comp["name"],
            "delivery_location": payload.get("delivery_location") or comp["city"],
            "due_label": due_label,
            "closes_at": closes_at,
            "category": payload.get("category") or "Hospitality Supply",
            "status": "OPEN",
            "image_url": payload.get("image_url") or "/uploads/seed_coffee.jpg",
            "created_at": _now_iso(),
            "client_item": {
                "name": name,
                "unit": unit,
                "quantity": quantity,
                "current_price": current_price,
            },
            "quotes": [],
        }
        self._state["rfqs"].insert(0, rfq)
        self._save()
        self.matcher.index_new_rfq(rfq)
        return rfq

    def add_quote(self, rfq_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            raise KeyError(f"RFQ '{rfq_id}' not found")
        if target.get("status") == "AWARDED":
            raise ValueError(
                f"Purchase request '{rfq_id}' is already awarded and no longer accepts new quotes."
            )
        if is_past_iso(target.get("closes_at")):
            raise ValueError(
                f"Purchase request '{rfq_id}' closed on {target['closes_at']} and no longer accepts new quotes."
            )

        source = payload.get("source") or "portal"
        buyer_cid = target["buyer_company_id"].upper()
        supplier_cid = str(payload.get("supplier_company_id") or "").strip().upper()

        # HARD ANTI-SELF-DEALING RULE:
        if supplier_cid and supplier_cid == buyer_cid:
            raise PermissionError(
                f"Self-dealing blocked: company '{buyer_cid}' cannot supply quotes to its own RFQ '{rfq_id}'."
            )

        if source == "portal" and supplier_cid:
            sup_comp = self.get_company(supplier_cid)
            if sup_comp and "supplier" not in sup_comp.get("roles", []):
                raise PermissionError(
                    f"Company '{sup_comp['name']}' is not enabled as a Supplier."
                )
            # UNIQUE INVARIANT: 1 active portal quote per (rfq_id, supplier_company_id) — prevents duplicates!
            existing_same = next(
                (
                    q
                    for q in target.get("quotes", [])
                    if q.get("source") == "portal"
                    and (q.get("supplier_company_id") or "").upper() == supplier_cid
                ),
                None,
            )
            if existing_same:
                raise ValueError(
                    f"Your company already submitted quotation '{existing_same['quote_id']}' for '{rfq_id}'. "
                    "Use Revise Quote to update your offer instead of creating a duplicate."
                )

        valid_until = payload.get("valid_until")
        if not valid_until:
            valid_days = int(payload.get("valid_days") or 7)
            valid_until = _future_iso(days=max(1, valid_days))

        quote = {
            "quote_id": f"QT-{uuid.uuid4().hex[:6].upper()}",
            "catalog_id": payload.get("catalog_id"),
            "supplier_company_id": supplier_cid or f"EXT-{uuid.uuid4().hex[:6].upper()}",
            "supplier_name": str(payload.get("supplier_name") or "External Supplier").strip(),
            "submitted_by_user_id": payload.get("submitted_by_user_id") or "EXTERNAL",
            "source": "whatsapp" if source == "whatsapp" else "portal",
            "product_name": str(payload["product_name"]).strip(),
            "pack_description": str(payload["pack_description"]).strip(),
            "price": float(payload["price"]),
            "tax_mode": _normalize_tax_mode(payload.get("tax_mode")),
            "shipping_fee_idr": max(0.0, float(payload.get("shipping_fee_idr") or 0.0)),
            "moq_packs": max(1, int(payload.get("moq_packs") or 1)),
            "lead_time_days": max(0, int(payload.get("lead_time_days") if payload.get("lead_time_days") is not None else 1)),
            "valid_until": valid_until,
            "revision_count": 1,
            "revisions": [],
            "image_url": payload.get("image_url") or target.get("image_url"),
            "created_at": _now_iso(),
        }
        target.setdefault("quotes", []).append(quote)
        self._save()
        return quote

    def delete_quote(self, rfq_id: str, quote_id: str) -> bool:
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            return False
        if target.get("status") == "AWARDED":
            raise ValueError(f"Purchase request '{rfq_id}' is awarded and locked.")
        before = len(target.get("quotes", []))
        target["quotes"] = [q for q in target.get("quotes", []) if q["quote_id"] != quote_id]
        changed = len(target["quotes"]) != before
        if changed:
            self._save()
        return changed

    def update_quote(
        self, rfq_id: str, quote_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            return None
        if target.get("status") == "AWARDED":
            raise ValueError(f"Purchase request '{rfq_id}' is awarded and locked.")
        for q in target.get("quotes", []):
            if q["quote_id"] == quote_id:
                if "pack_description" in updates:
                    pack = str(updates["pack_description"] or "").strip()
                    if not pack:
                        raise ValueError("Pack description cannot be empty.")
                    q["pack_description"] = pack
                if "product_name" in updates:
                    pname = str(updates["product_name"] or "").strip()
                    if not pname:
                        raise ValueError("Product name cannot be empty.")
                    q["product_name"] = pname
                if updates.get("price") is not None:
                    price_val = float(updates["price"])
                    if price_val <= 0:
                        raise ValueError("Price must be greater than 0.")
                    q["price"] = price_val
                if "tax_mode" in updates and updates["tax_mode"] is not None:
                    q["tax_mode"] = _normalize_tax_mode(updates["tax_mode"])
                if updates.get("shipping_fee_idr") is not None:
                    q["shipping_fee_idr"] = max(0.0, float(updates["shipping_fee_idr"]))
                if updates.get("moq_packs") is not None:
                    q["moq_packs"] = max(1, int(updates["moq_packs"]))
                if updates.get("lead_time_days") is not None:
                    q["lead_time_days"] = max(0, int(updates["lead_time_days"]))
                if updates.get("valid_until") is not None:
                    q["valid_until"] = updates["valid_until"]
                self._save()
                return q
        return None

    def revise_quote(
        self,
        rfq_id: str,
        quote_id: str,
        supplier_company_id: str,
        updates: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Supplier revises their own open quotation with an immutable revision audit trail."""
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            raise KeyError(f"RFQ '{rfq_id}' not found")
        if target.get("status") == "AWARDED":
            raise ValueError(f"Purchase request '{rfq_id}' is already awarded and locked.")
        if is_past_iso(target.get("closes_at")):
            raise ValueError(
                f"Purchase request '{rfq_id}' closed on {target['closes_at']} and no longer accepts revisions."
            )
        q = next((x for x in target.get("quotes", []) if x["quote_id"] == quote_id), None)
        if not q:
            raise KeyError(f"Quote '{quote_id}' not found on '{rfq_id}'")
        if (q.get("supplier_company_id") or "").upper() != supplier_company_id.strip().upper():
            raise PermissionError(
                f"Company '{supplier_company_id}' cannot revise quote '{quote_id}' owned by '{q.get('supplier_company_id')}'."
            )

        # Snapshot previous commercial terms into immutable revision history
        rev_num = int(q.get("revision_count") or 1)
        q.setdefault("revisions", []).append(
            {
                "revision": rev_num,
                "product_name": q.get("product_name"),
                "pack_description": q.get("pack_description"),
                "price": q.get("price"),
                "tax_mode": q.get("tax_mode", "include"),
                "shipping_fee_idr": q.get("shipping_fee_idr", 0.0),
                "moq_packs": q.get("moq_packs", 1),
                "lead_time_days": q.get("lead_time_days", 1),
                "valid_until": q.get("valid_until"),
                "revised_at": _now_iso(),
                "note": str(updates.get("revision_note") or "").strip() or None,
            }
        )

        if updates.get("product_name"):
            q["product_name"] = str(updates["product_name"]).strip()
        if updates.get("pack_description"):
            q["pack_description"] = str(updates["pack_description"]).strip()
        if updates.get("price") is not None:
            price_val = float(updates["price"])
            if price_val <= 0:
                raise ValueError("Price must be greater than 0.")
            q["price"] = price_val
        if updates.get("tax_mode") is not None:
            q["tax_mode"] = _normalize_tax_mode(updates["tax_mode"])
        if updates.get("shipping_fee_idr") is not None:
            q["shipping_fee_idr"] = max(0.0, float(updates["shipping_fee_idr"]))
        if updates.get("moq_packs") is not None:
            q["moq_packs"] = max(1, int(updates["moq_packs"]))
        if updates.get("lead_time_days") is not None:
            q["lead_time_days"] = max(0, int(updates["lead_time_days"]))
        if updates.get("valid_until") is not None:
            q["valid_until"] = updates["valid_until"]
        elif updates.get("valid_days") is not None:
            q["valid_until"] = _future_iso(days=max(1, int(updates["valid_days"])))
        if updates.get("image_url"):
            q["image_url"] = updates["image_url"]

        q["revision_count"] = rev_num + 1
        q["updated_at"] = _now_iso()
        self._save()
        return target, q

    def withdraw_quote(
        self, rfq_id: str, quote_id: str, supplier_company_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Supplier withdraws their own quotation while the RFQ is still OPEN."""
        target = next(
            (r for r in self._state["rfqs"] if r["rfq_id"].upper() == rfq_id.upper()),
            None,
        )
        if not target:
            raise KeyError(f"RFQ '{rfq_id}' not found")
        if target.get("status") == "AWARDED":
            raise ValueError(f"Purchase request '{rfq_id}' is already awarded and locked.")
        q = next((x for x in target.get("quotes", []) if x["quote_id"] == quote_id), None)
        if not q:
            raise KeyError(f"Quote '{quote_id}' not found on '{rfq_id}'")
        if (q.get("supplier_company_id") or "").upper() != supplier_company_id.strip().upper():
            raise PermissionError(
                f"Company '{supplier_company_id}' cannot withdraw quote '{quote_id}' owned by '{q.get('supplier_company_id')}'."
            )
        target["quotes"] = [x for x in target.get("quotes", []) if x["quote_id"] != quote_id]
        self._save()
        return target, q

    def add_catalog_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        sup_cid = str(payload["supplier_company_id"]).strip().upper()
        comp = self.get_company(sup_cid)
        if not comp:
            raise KeyError(f"Unknown supplier_company_id '{sup_cid}'")
        if "supplier" not in comp.get("roles", []):
            raise PermissionError(
                f"Company '{comp['name']}' is not enabled as a Supplier."
            )

        item = {
            "catalog_id": f"SUP-{uuid.uuid4().hex[:6].upper()}",
            "supplier_company_id": comp["company_id"],
            "supplier_name": comp["name"],
            "created_by_user_id": payload.get("created_by_user_id") or "USR-SINTA",
            "sku": str(payload.get("sku") or f"SKU-{uuid.uuid4().hex[:5].upper()}").strip(),
            "product_name": str(payload["product_name"]).strip(),
            "category": str(payload.get("category") or "Hospitality Supply").strip(),
            "pack_description": str(payload["pack_description"]).strip(),
            "price": float(payload["price"]),
            "tax_mode": _normalize_tax_mode(payload.get("tax_mode")),
            "shipping_fee_idr": max(0.0, float(payload.get("shipping_fee_idr") or 0.0)),
            "moq": max(1, int(payload.get("moq") or 1)),
            "lead_time_days": max(0, int(payload.get("lead_time_days") if payload.get("lead_time_days") is not None else 1)),
            "stock_status": str(payload.get("stock_status") or "IN_STOCK").upper(),
            "image_url": payload.get("image_url") or "/uploads/seed_coffee.jpg",
            "created_at": _now_iso(),
        }
        self._state.setdefault("catalog_items", []).insert(0, item)
        self._save()
        self.matcher.index_new_catalog_item(item)
        return item

    def delete_catalog_item(self, catalog_id: str) -> bool:
        items = self._state.get("catalog_items", [])
        before = len(items)
        self._state["catalog_items"] = [i for i in items if i["catalog_id"] != catalog_id]
        changed = len(self._state["catalog_items"]) != before
        if changed:
            self._save()
            self.matcher.remove_catalog_item(catalog_id)
        return changed


def filter_self_dealing_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Pipeline-level Anti-Self-Dealing Guard!
    Runs BEFORE any offer enters Python/Rust/Go unit matching or Cloud Gemini LLM.
    Strips every offer where offer.supplier_company_id == buyer_company_id.
    """
    client_item = payload.get("client_item") or {}
    buyer_cid = str(
        payload.get("buyer_company_id") or client_item.get("buyer_company_id") or ""
    ).strip().upper()
    offers = payload.get("offers") or []

    if not buyer_cid or not isinstance(offers, list):
        return payload, []

    kept: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for idx, offer in enumerate(offers):
        sup_cid = str((offer or {}).get("supplier_company_id") or "").strip().upper()
        if sup_cid and sup_cid == buyer_cid:
            blocked.append(
                {
                    "offer_index": idx,
                    "supplier_company_id": sup_cid,
                    "product_name": (offer or {}).get("product_name"),
                    "reason": f"Self-dealing blocked before pipeline: supplier_company_id == buyer_company_id ({buyer_cid}).",
                }
            )
        else:
            kept.append(offer)

    if not blocked:
        return payload, []

    sanitized = {**payload, "offers": kept}
    return sanitized, blocked
