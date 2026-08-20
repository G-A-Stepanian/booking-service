import os

from decimal import Decimal, InvalidOperation
from uuid import uuid4

from flask import Flask, jsonify, render_template, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL",
    "sqlite:///bookings.db",
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.String(36), primary_key=True)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    status = db.Column(db.String(20), nullable=False, default="active")

    __table_args__ = (
        CheckConstraint(
            "total_amount > 0",
            name="total_amount_must_be_positive",
        ),
        CheckConstraint(
            "paid_amount >= 0",
            name="paid_amount_must_not_be_negative",
        ),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "total_amount": f"{self.total_amount:.2f}",
            "paid_amount": f"{self.paid_amount:.2f}",
            "status": self.status,
        }


def parse_positive_amount(value, field_name):
    if value is None:
        raise ValueError(f"Поле '{field_name}' обязательно.")

    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Поле '{field_name}' должно быть числом.")

    if amount <= 0:
        raise ValueError(f"Поле '{field_name}' должно быть больше нуля.")

    return amount


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "Ресурс не найден."}), 404


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/bookings", methods=["POST"])
def create_booking():
    data = request.get_json(silent=True) or {}

    try:
        total_amount = parse_positive_amount(
            data.get("total_amount"),
            "total_amount",
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    booking = Booking(
        id=str(uuid4()),
        total_amount=total_amount,
        paid_amount=Decimal("0.00"),
        status="active",
    )

    db.session.add(booking)
    db.session.commit()

    return jsonify(booking.to_dict()), 201


@app.route("/bookings/<booking_id>", methods=["GET"])
def get_booking(booking_id):
    booking = db.session.get(Booking, booking_id)

    if booking is None:
        return jsonify({"error": "Бронирование не найдено."}), 404

    return jsonify(booking.to_dict()), 200


@app.route("/bookings/<booking_id>/payments", methods=["POST"])
def add_payment(booking_id):
    data = request.get_json(silent=True) or {}
    booking = db.session.get(Booking, booking_id)

    if booking is None:
        return jsonify({"error": "Бронирование не найдено."}), 404

    if booking.status == "cancelled":
        return jsonify({
            "error": "Нельзя внести платёж в отменённое бронирование."
        }), 409

    if booking.status == "paid":
        return jsonify({
            "error": "Бронирование уже оплачено полностью."
        }), 409

    try:
        amount = parse_positive_amount(data.get("amount"), "amount")
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    new_paid_amount = booking.paid_amount + amount

    if new_paid_amount > booking.total_amount:
        return jsonify({
            "error": "Платёж превышает оставшуюся сумму.",
            "remaining_amount": (
                f"{booking.total_amount - booking.paid_amount:.2f}"
            ),
        }), 400

    booking.paid_amount = new_paid_amount

    if booking.paid_amount == booking.total_amount:
        booking.status = "paid"

    db.session.commit()

    return jsonify(booking.to_dict()), 200


@app.route("/bookings/<booking_id>/cancel", methods=["POST"])
def cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)

    if booking is None:
        return jsonify({"error": "Бронирование не найдено."}), 404

    if booking.status == "cancelled":
        return jsonify(booking.to_dict()), 200

    if booking.status == "paid":
        return jsonify({
            "error": "Полностью оплаченное бронирование нельзя отменить."
        }), 409

    booking.status = "cancelled"
    db.session.commit()

    return jsonify(booking.to_dict()), 200


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)

