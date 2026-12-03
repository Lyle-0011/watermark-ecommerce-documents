import pytest

from src.order_documents import OrderDocument, should_watermark


def test_fulfilled_order_is_marked_before_external_sharing():
    order = OrderDocument("order-1042", "buyer@example.com", "fulfilled", "pdf")

    assert should_watermark(order.status) is True
    assert should_watermark("pending") is False
