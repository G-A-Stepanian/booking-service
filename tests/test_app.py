import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest

from app import app, db


@pytest.fixture()
def client():
    app.config["TESTING"] = True

    with app.app_context():
        db.drop_all()
        db.create_all()

        with app.test_client() as test_client:
            yield test_client

        db.session.remove()
        db.drop_all()


def create_booking(client, total_amount="100.00"):
    response = client.post(
        "/bookings",
        json={"total_amount": total_amount},
    )

    assert response.status_code == 201

    return response.get_json()


def test_create_booking(client):
    booking = create_booking(client, "150.00")

    assert booking["total_amount"] == "150.00"
    assert booking["paid_amount"] == "0.00"
    assert booking["status"] == "active"


def test_booking_becomes_paid_after_full_payment(client):
    booking = create_booking(client, "100.00")

    first_payment = client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "40.00"},
    )

    assert first_payment.status_code == 200
    assert first_payment.get_json()["paid_amount"] == "40.00"
    assert first_payment.get_json()["status"] == "active"

    second_payment = client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "60.00"},
    )

    assert second_payment.status_code == 200
    assert second_payment.get_json()["paid_amount"] == "100.00"
    assert second_payment.get_json()["status"] == "paid"


def test_payment_for_paid_booking_is_rejected(client):
    booking = create_booking(client, "100.00")

    client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "100.00"},
    )

    response = client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "1.00"},
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "Бронирование уже оплачено полностью."
    )


def test_cancel_booking_and_repeat_cancel(client):
    booking = create_booking(client, "100.00")

    first_cancel = client.post(f"/bookings/{booking['id']}/cancel")
    second_cancel = client.post(f"/bookings/{booking['id']}/cancel")

    assert first_cancel.status_code == 200
    assert first_cancel.get_json()["status"] == "cancelled"

    assert second_cancel.status_code == 200
    assert second_cancel.get_json()["status"] == "cancelled"


def test_payment_for_cancelled_booking_is_rejected(client):
    booking = create_booking(client, "100.00")

    client.post(f"/bookings/{booking['id']}/cancel")

    response = client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "30.00"},
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "Нельзя внести платёж в отменённое бронирование."
    )


def test_overpayment_is_rejected(client):
    booking = create_booking(client, "100.00")

    response = client.post(
        f"/bookings/{booking['id']}/payments",
        json={"amount": "101.00"},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Платёж превышает оставшуюся сумму."
    )


def test_invalid_booking_amount_is_rejected(client):
    response = client.post(
        "/bookings",
        json={"total_amount": "0"},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == (
        "Поле 'total_amount' должно быть больше нуля."
    )


def test_unknown_booking_returns_404(client):
    response = client.get(
        "/bookings/00000000-0000-0000-0000-000000000000"
    )

    assert response.status_code == 404
    assert response.get_json()["error"] == "Бронирование не найдено."
