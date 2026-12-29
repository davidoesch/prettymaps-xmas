"""Example print-provider adapters (Prodigi, Gelato, and generic photo-lab export).

Notes on provider API availability:
- Prodigi & Gelato offer public self-serve REST APIs with sandbox / draft modes
  and European/Swiss fulfillment. Both expect artwork to be reachable via HTTPS
  URLs (e.g. a presigned S3 / Cloudflare R2 / GCS URL) or pre-uploaded assets.
- Many consumer photo labs (such as traditional Swiss/European retail photo
  printers) do NOT offer a public self-serve REST API for consumer orders (only
  web/desktop/mobile editors, or contract-based B2B integrations). The generic
  `PrintLabExportProvider` validates 300 DPI print specs and emits a clean
  manifest showing where a B2B endpoint or upload step can be plugged in.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

from .base import CardAssets, CardOrderProvider, OrderResult, Recipient


# ---------------------------------------------------------------------------
# 1. Prodigi (v5 Orders REST API — public API + sandbox mode)
#    Docs: https://www.prodigi.com/print-api/docs/
# ---------------------------------------------------------------------------
class ProdigiProvider(CardOrderProvider):
    """Order multi-panel greeting cards via the Prodigi v5 REST API.

    Environment variables:
      - PRODIGI_API_KEY: API key (`sandbox_...` for testing, `live_...` for live)
      - PRODIGI_SKU:     Greeting card SKU from `GET /v5/catalogue`
                         (default placeholder: `GLOBAL-GC-5X7`)
    """

    name = "prodigi"
    supports_public_api = True
    endpoint = "https://api.prodigi.com/v5/orders"

    def __init__(
        self,
        api_key: str | None = None,
        sku: str | None = None,
        shipping_method: str = "Standard",
        auto_submit: bool = False,
    ) -> None:
        self.api_key = api_key or os.getenv("PRODIGI_API_KEY", "")
        self.sku = sku or os.getenv("PRODIGI_SKU", "GLOBAL-GC-5X7")
        self.shipping_method = shipping_method
        # Keep False by default so orders are created as drafts for review.
        self.auto_submit = auto_submit

    def build_payload(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
    ) -> dict[str, Any]:
        # EXPAND HERE: upload `assets.front_path` / `assets.inside_path` to your
        # object storage (e.g. S3/R2 presigned URL) or Prodigi's asset upload
        # endpoint if `front_url` / `inside_url` are not already provided.
        front_url = assets.front_url or f"https://example.invalid/upload/{assets.front_path.name}"
        inside_url = assets.inside_url or f"https://example.invalid/upload/{assets.inside_path.name}"
        ref = reference or f"xmas-{recipient.first_name}-{recipient.last_name}".lower().replace(" ", "-")

        return {
            "merchantReference": ref,
            "shippingMethod": self.shipping_method,
            "recipient": {
                "name": recipient.full_name,
                "email": recipient.email or None,
                "address": {
                    "line1": recipient.street,
                    "townOrCity": recipient.city,
                    "postalOrZipCode": recipient.postal_code,
                    "countryCode": recipient.country_code,
                },
            },
            "items": [
                {
                    "merchantReference": f"{ref}-card",
                    "sku": self.sku,
                    "copies": quantity,
                    "sizing": "fillPrintArea",
                    # Verify exact printArea names for your chosen SKU via /v5/catalogue.
                    "assets": [
                        {"printArea": "Outer", "url": front_url},
                        {"printArea": "Inner", "url": inside_url},
                    ],
                }
            ],
            "submit": self.auto_submit,
        }

    def submit_order(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
        dry_run: bool = True,
    ) -> OrderResult:
        errors = self.validate_assets(assets)
        payload = self.build_payload(recipient, assets, quantity=quantity, reference=reference)
        if errors:
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="validation_error",
                dry_run=dry_run,
                message="; ".join(errors),
                payload=payload,
            )
        if dry_run:
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="dry_run",
                dry_run=True,
                message=f"Would POST to {self.endpoint} (set PRODIGI_API_KEY and pass --live to send).",
                payload=payload,
            )
        if not self.api_key:
            raise RuntimeError("PRODIGI_API_KEY is required for --live orders.")
        if not (assets.front_url and assets.inside_url):
            raise RuntimeError("Provide --asset-base-url (or hosted URLs) before sending --live Prodigi orders.")

        resp = requests.post(
            self.endpoint,
            headers={"X-API-Key": self.api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        order_id = data.get("order", {}).get("id") or data.get("id")
        return OrderResult(
            provider=self.name,
            recipient=recipient.full_name,
            status="submitted" if self.auto_submit else "draft_created",
            dry_run=False,
            order_id=order_id,
            message="Order created in Prodigi.",
            payload=data,
        )


# ---------------------------------------------------------------------------
# 2. Gelato (v4 Orders REST API — localized European/Swiss fulfillment)
#    Docs: https://dashboard.gelato.com/docs/
# ---------------------------------------------------------------------------
class GelatoProvider(CardOrderProvider):
    """Order greeting cards via the Gelato v4 Orders REST API.

    Environment variables:
      - GELATO_API_KEY:     API key from the Gelato dashboard
      - GELATO_PRODUCT_UID: Product UID from Gelato's Product Catalog API
    """

    name = "gelato"
    supports_public_api = True
    endpoint = "https://order.gelatoapis.com/v4/orders"

    def __init__(
        self,
        api_key: str | None = None,
        product_uid: str | None = None,
        currency: str = "CHF",
        order_type: str = "draft",  # "draft" for manual approval, "order" to charge immediately
    ) -> None:
        self.api_key = api_key or os.getenv("GELATO_API_KEY", "")
        self.product_uid = product_uid or os.getenv(
            "GELATO_PRODUCT_UID",
            "cards_pf_a6_pt_350-gsm-coated-silk_cl_4-4_hor",  # replace with live UID from Product API
        )
        self.currency = currency
        self.order_type = order_type

    def build_payload(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
    ) -> dict[str, Any]:
        # EXPAND HERE: Gelato expects a multi-page print-ready PDF matching the
        # selected product's trim + bleed template. You can combine `vorderseite`
        # and `innenseite` into a PDF and upload it to a public/presigned URL.
        file_url = assets.pdf_url or assets.front_url or f"https://example.invalid/upload/{assets.front_path.name}"
        ref = reference or f"xmas-{recipient.first_name}-{recipient.last_name}".lower().replace(" ", "-")

        return {
            "orderType": self.order_type,
            "orderReferenceId": ref,
            "customerReferenceId": ref,
            "currency": self.currency,
            "shipmentMethodUid": "normal",
            "shippingAddress": {
                "firstName": recipient.first_name,
                "lastName": recipient.last_name,
                "addressLine1": recipient.street,
                "postCode": recipient.postal_code,
                "city": recipient.city,
                "country": recipient.country_code,
                "email": recipient.email or "sender@example.com",
                "phone": recipient.phone,
            },
            "items": [
                {
                    "itemReferenceId": f"{ref}-item-1",
                    "productUid": self.product_uid,
                    "quantity": quantity,
                    "files": [{"type": "default", "url": file_url}],
                }
            ],
        }

    def submit_order(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
        dry_run: bool = True,
    ) -> OrderResult:
        errors = self.validate_assets(assets)
        payload = self.build_payload(recipient, assets, quantity=quantity, reference=reference)
        if errors:
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="validation_error",
                dry_run=dry_run,
                message="; ".join(errors),
                payload=payload,
            )
        if dry_run:
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="dry_run",
                dry_run=True,
                message=f"Would POST to {self.endpoint} (set GELATO_API_KEY and pass --live to send).",
                payload=payload,
            )
        if not self.api_key:
            raise RuntimeError("GELATO_API_KEY is required for --live orders.")
        if not (assets.pdf_url or assets.front_url):
            raise RuntimeError("Provide --asset-base-url (or hosted PDF URL) before sending --live Gelato orders.")

        resp = requests.post(
            self.endpoint,
            headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return OrderResult(
            provider=self.name,
            recipient=recipient.full_name,
            status=data.get("fulfillmentStatus", self.order_type),
            dry_run=False,
            order_id=data.get("id"),
            message="Order created in Gelato.",
            payload=data,
        )


# ---------------------------------------------------------------------------
# 3. Generic photo-lab export (spec validation + manifest / B2B expansion hook)
# ---------------------------------------------------------------------------
class PrintLabExportProvider(CardOrderProvider):
    """Validator & order manifest hook for folded 20 x 10 cm greeting cards.

    Use this adapter for consumer photo labs that do not expose a public
    self-serve REST API, or as a starting point for a contract-based B2B lab
    integration.
    """

    name = "print-lab"
    supports_public_api = False
    product_label = "Folded greeting card (landscape, 20 x 10 cm closed / 20 x 20 cm open)"
    expected_front_px: tuple[int, int] | None = (2362, 1181)  # 200 x 100 mm @ 300 DPI
    expected_inside_px: tuple[int, int] | None = (2362, 2362)  # 200 x 200 mm @ 300 DPI
    notes = (
        "Validates 300 DPI folded-card dimensions and exports a manifest for manual "
        "upload to a consumer photo lab, or plug a custom B2B endpoint into submit_order()."
    )

    def validate_assets(self, assets: CardAssets) -> list[str]:
        errors = super().validate_assets(assets)
        if errors:
            return errors
        from PIL import Image

        for label, path, expected in [
            ("front", assets.front_path, self.expected_front_px),
            ("inside", assets.inside_path, self.expected_inside_px),
        ]:
            if expected is None:
                continue
            with Image.open(path) as im:
                if im.size != expected:
                    errors.append(
                        f"{self.name} {label} size is {im.size[0]}x{im.size[1]} px "
                        f"(expected {expected[0]}x{expected[1]} px at 300 DPI)"
                    )
        return errors

    def build_payload(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
    ) -> dict[str, Any]:
        return {
            "provider": self.name,
            "product": self.product_label,
            "reference": reference or recipient.full_name,
            "quantity": quantity,
            "recipient": {
                "name": recipient.full_name,
                "street": recipient.street,
                "postal_code": recipient.postal_code,
                "city": recipient.city,
                "country_code": recipient.country_code,
            },
            "files": {
                "front": str(assets.front_path),
                "inside": str(assets.inside_path),
            },
            "notes": self.notes,
        }

    def submit_order(
        self,
        recipient: Recipient,
        assets: CardAssets,
        *,
        quantity: int = 1,
        reference: str = "",
        dry_run: bool = True,
    ) -> OrderResult:
        errors = self.validate_assets(assets)
        payload = self.build_payload(recipient, assets, quantity=quantity, reference=reference)
        if errors:
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="validation_error",
                dry_run=dry_run,
                message="; ".join(errors),
                payload=payload,
            )

        # EXPAND HERE: if you have a commercial B2B partner API contract with
        # a photo lab (or a custom upload pipeline), send `payload` and the
        # validated JPG/PNG files here when `dry_run` is False.
        if not dry_run:
            manifest_path = assets.front_path.parent / f"order_{self.name}.json"
            manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return OrderResult(
                provider=self.name,
                recipient=recipient.full_name,
                status="manifest_exported",
                dry_run=False,
                message=f"Validated specs and wrote {manifest_path.name}. {self.notes}",
                payload=payload,
            )

        return OrderResult(
            provider=self.name,
            recipient=recipient.full_name,
            status="dry_run",
            dry_run=True,
            message=f"Specs OK. {self.notes}",
            payload=payload,
        )


PROVIDERS: dict[str, type[CardOrderProvider]] = {
    "prodigi": ProdigiProvider,
    "gelato": GelatoProvider,
    "print-lab": PrintLabExportProvider,
}


def get_provider(name: str, **kwargs: Any) -> CardOrderProvider:
    key = name.lower().strip()
    if key not in PROVIDERS:
        raise ValueError(f"Unknown provider {name!r}. Choose from: {', '.join(PROVIDERS)}")
    return PROVIDERS[key](**kwargs)
