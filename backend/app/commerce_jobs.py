"""Run from backend: python -m app.commerce_jobs expire-orders --limit 100."""
import argparse
import logging
import time
from sqlalchemy import select
from fastapi import HTTPException
from . import main  # Register routers before importing services that use auth dependencies.
from .db import Order, now
from .commerce import OrderService


def expire_orders(limit=100):
    with main.Session() as db:
        candidates = db.execute(select(Order.user_id, Order.order_no).where(
            Order.status == 'pending', Order.expires_at <= now())
            .order_by(Order.id).limit(limit)).all()
    count = 0
    for uid, number in candidates:
        with main.Session.begin() as db:
            order = OrderService.get_locked(db, uid, number)
            if order.status == 'pending' and order.expires_at and order.expires_at <= now():
                try:
                    OrderService.cancel(db, uid, number, expired=True)
                    count += 1
                except HTTPException:
                    # Provider uncertainty keeps coupon locked and order pending.
                    db.rollback()
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['expire-orders','run'])
    parser.add_argument('--limit', type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000:
        parser.error('limit must be between 1 and 10000')
    if args.action=='expire-orders':
        print(f'Expired {expire_orders(args.limit)} orders')
    else:
        while True:
            try:
                count=expire_orders(args.limit)
                if count:logging.warning('Expired %s commerce orders',count)
            except Exception:
                logging.exception('Commerce expiration job failed; will retry')
            time.sleep(60)
