"""In-app first-month-free banner: free_month_offer in /api/usage and the lowpages1m checkout offer."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from services import billing


def _row(free=0, sub=None, customer=None):
    return {
        "free_pages": free,
        "free_expires_at": datetime.now(timezone.utc) + timedelta(days=30),
        "plan_pages": 0,
        "pack_pages": 0,
        "sub_pack_pages": 0,
        "stripe_subscription_id": sub,
        "stripe_customer_id": customer,
    }


def _usage(client, row, never=True):
    with patch("main.ensure_free_grant", return_value=row), patch("main.never_subscribed", return_value=never) as ns:
        return client.get("/api/usage").json(), ns


@pytest.mark.usefixtures("no_db_review_claim")
class TestUsageFlag:
    def test_shown_at_five_pages_left(self, client):
        body, _ = _usage(client, _row(free=5))
        assert body["free_month_offer"] is True

    def test_shown_at_zero_pages_left(self, client):
        body, _ = _usage(client, _row(free=0))
        assert body["free_month_offer"] is True

    def test_hidden_above_threshold_without_stripe_lookup(self, client):
        body, ns = _usage(client, _row(free=6))
        assert body["free_month_offer"] is False
        ns.assert_not_called()

    def test_hidden_for_subscribers(self, client):
        body, ns = _usage(client, _row(free=0, sub="sub_1"))
        assert body["free_month_offer"] is False
        ns.assert_not_called()

    def test_hidden_for_returning_subscribers(self, client):
        body, _ = _usage(client, _row(free=2), never=False)
        assert body["free_month_offer"] is False

    def test_lookup_failure_hides_banner(self, client):
        with patch("main.ensure_free_grant", return_value=_row(free=1)), \
             patch("main.never_subscribed", side_effect=RuntimeError("stripe down")):
            body = client.get("/api/usage").json()
        assert body["free_month_offer"] is False


class TestNeverSubscribed:
    def test_no_customer_means_never_subscribed(self):
        with patch.object(billing, "get_billing", return_value=_row()):
            assert billing.never_subscribed("u") is True

    def test_customer_without_subscriptions(self, monkeypatch):
        monkeypatch.setattr(billing, "_STRIPE_KEY", "sk_test")
        with patch.object(billing, "get_billing", return_value=_row(customer="cus_1")), \
             patch.object(billing.stripe.Subscription, "list", return_value=SimpleNamespace(data=[])):
            assert billing.never_subscribed("u") is True

    def test_customer_with_past_subscription(self, monkeypatch):
        monkeypatch.setattr(billing, "_STRIPE_KEY", "sk_test")
        with patch.object(billing, "get_billing", return_value=_row(customer="cus_1")), \
             patch.object(billing.stripe.Subscription, "list", return_value=SimpleNamespace(data=[object()])):
            assert billing.never_subscribed("u") is False

    def test_stripe_unconfigured_fails_closed(self, monkeypatch):
        monkeypatch.setattr(billing, "_STRIPE_KEY", "")
        with patch.object(billing, "get_billing", return_value=_row(customer="cus_1")):
            assert billing.never_subscribed("u") is False


def test_lowpages_offer_is_a_30_day_trial():
    assert billing.offer_trial_days(billing.LOW_PAGES_OFFER) == 30


@pytest.mark.parametrize("free, expected", [(5, "lowpages1m"), (0, "lowpages1m"), (6, None)])
def test_checkout_honors_lowpages_offer_only_when_running_out(client, free, expected):
    with patch("main.ensure_free_grant", return_value=_row(free=free)), \
         patch("main.create_checkout_session", return_value={"url": "https://stripe/x", "sessionId": "cs_1"}) as create:
        r = client.post("/api/billing/checkout-session", json={"mode": "subscription", "offer": "lowpages1m"})
    assert r.status_code == 200
    assert create.call_args.kwargs["offer"] == expected


def test_checkout_leaves_other_offers_alone(client):
    with patch("main.ensure_free_grant", return_value=_row(free=50)), \
         patch("main.create_checkout_session", return_value={"url": "https://stripe/x", "sessionId": "cs_1"}) as create:
        client.post("/api/billing/checkout-session", json={"mode": "subscription", "offer": "linkedin1m"})
    assert create.call_args.kwargs["offer"] == "linkedin1m"
