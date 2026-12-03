import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


BASE_URL = "https://api.infrai.cc/v1"
WATERMARK_CAPABILITY = "pdf.watermark"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str, opener=urllib.request.urlopen):
        self.api_key = api_key
        self.opener = opener

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"{BASE_URL}{path}",
            data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(4):
            try:
                response = self.opener(request)
                status = getattr(response, "status", 200)
                raw = response.read().decode("utf-8")
                retry_after = response.headers.get("Retry-After")
            except urllib.error.HTTPError as exc:
                status = exc.code
                raw = exc.read().decode("utf-8")
                retry_after = exc.headers.get("Retry-After")
            try:
                envelope = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise InfraiError("INVALID_RESPONSE", raw, status) from exc
            if not envelope.get("ok"):
                if status == 429 and attempt < 3:
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            return envelope
        raise InfraiError("REQUEST_REJECTED", {"status": 429}, 429)

    def create_bucket(self, bucket: str) -> dict[str, Any]:
        return self.request("POST", "/v1/storage/bucket/create", {"name": bucket})

    def watermark(self, pdf_base64: str, text: str) -> dict[str, Any]:
        return self.request(
            "POST",
            "/v1/pdf/watermark",
            {"pdf": pdf_base64, "text": text, "opacity": 0.18, "position": "center"},
        )

    def download_link(self, bucket: str, key: str, idempotency_key: str) -> str:
        encoded_bucket = urllib.parse.quote(bucket, safe="")
        encoded_key = urllib.parse.quote(key, safe="/")
        envelope = self.request(
            "POST",
            f"/v1/storage/object/presign/{encoded_bucket}/{encoded_key}",
            {"op": "get", "expires_seconds": 900, "response_disposition": "attachment", "idempotency_key": idempotency_key},
        )
        return envelope["data"]["url"]


@dataclass(frozen=True)
class OrderDocument:
    order_id: str
    customer_email: str
    status: str
    pdf_base64: str


def should_watermark(status: str) -> bool:
    return status in {"paid", "fulfilled", "shipped"}


def share_order_document(client: InfraiClient, order: OrderDocument, bucket: str) -> str:
    client.create_bucket(bucket)
    if not should_watermark(order.status):
        raise ValueError(f"order {order.order_id} is not ready for external sharing")
    marked = client.watermark(order.pdf_base64, f"Order {order.order_id}")
    marked_pdf = marked["data"]["pdf"]
    object_key = f"orders/{order.order_id}/receipt-watermarked.pdf"
    put_url = client.request(
        "POST",
        f"/v1/storage/object/presign/{urllib.parse.quote(bucket, safe='')}/{urllib.parse.quote(object_key, safe='/')}",
        {"op": "put", "expires_seconds": 900, "content_type": "application/pdf", "idempotency_key": f"store-{order.order_id}"},
    )["data"]["url"]
    upload_request = urllib.request.Request(put_url, data=base64.b64decode(marked_pdf), method="PUT", headers={"Content-Type": "application/pdf"})
    client.opener(upload_request).read()
    return client.download_link(bucket, object_key, f"link-{order.order_id}")


def main() -> None:
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise SystemExit("Set INFRAI_API_KEY before running the example.")
    order = OrderDocument("order-1042", "buyer@example.com", "fulfilled", "JVBERi0xLjQK")
    link = share_order_document(InfraiClient(api_key), order, "ecommerce-document-demo")
    print(json.dumps({"order_id": order.order_id, "status": order.status, "share_url": link}))


if __name__ == "__main__":
    main()
