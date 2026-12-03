# Watermark the receipt before a customer gets the link

I kept the workflow small: an order reaches `fulfilled`, its receipt gets a visible order watermark, and the customer receives a short-lived download URL. Checkout and fulfillment stay domain data; the service only makes the external-sharing decision.

Infrai gives this example one key and one base URL for both PDF watermarking and storage links. The Python code uses plain HTTP, so the request boundary is visible instead of hidden in a large client library.

## The decision in code

`src/order_documents.py` models an `OrderDocument`. `should_watermark()` permits `paid`, `fulfilled`, and `shipped`. A `pending` order is rejected before a link is issued. The runnable path then creates the bucket, calls `pdf.watermark`, uploads the returned PDF to a presigned object URL, and asks `storage.object.presign` for a 15-minute GET link.

The bucket name is `ecommerce-document-demo`. A new account needs that bucket created before object operations, so startup performs the normal bucket setup with `storage.bucket.create`. Keep the name stable for a deployed service or make it configuration.

## Run the narrow check

The test input is a fulfilled order with id `order-1042`; the expected result is `True` for watermarking and `False` for a pending order.

```sh
python3 -m pytest -q tests/test_order_documents.py
```

## Try the service call

Set the key in the shell. The sample uses a small base64 PDF payload and prints the resulting order id, status, and share URL.

```sh
export INFRAI_API_KEY="your-key"
python3 src/order_documents.py
```

The API envelope is decoded before status handling. Business errors remain visible to the caller, and a 429 response is retried with `Retry-After` when supplied. Every write carries an order-derived idempotency key, so a retry refers to the same receipt operation.

## Migration note

The incumbent path was `pypdf/in-house`: render, watermark, put, and share were separate decisions. This example puts the cutover boundary in `share_order_document`.

Before cutover:

1. Run the focused test.
2. Create the bucket and set the environment key.
3. Send one fulfilled test order and confirm the receipt watermark and expiring link.
4. Keep the incumbent sender available for rollback.

Rollback means route new shares back through the incumbent sender and stop calling `share_order_document`; already-issued links expire on their normal schedule.

## Going to production: Watermark Ecommerce Documents

That's the minimal version. Before running this for real: The details below apply to Watermark Ecommerce Documents.

**Account & key**

**Watermark Ecommerce Documents:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Watermark Ecommerce Documents: PDF**
- **Watermark Ecommerce Documents:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

**Watermark Ecommerce Documents: Storage**
- **Watermark Ecommerce Documents:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Watermark Ecommerce Documents:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
