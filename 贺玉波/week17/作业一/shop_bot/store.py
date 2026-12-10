"""本地 mock 电商数据：商品、订单、物流、政策。

数据在进程内缓存一次；订单日期用「距今天数」表达，保证任何时间运行结论一致。
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DATA_DIR


def _read(name: str) -> Any:
    path: Path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def products() -> dict[str, dict[str, Any]]:
    return {item["product_id"]: item for item in _read("products.json")}


@lru_cache(maxsize=1)
def promotions() -> list[dict[str, Any]]:
    return _read("promotions.json")


@lru_cache(maxsize=1)
def orders() -> dict[str, dict[str, Any]]:
    raw = _read("orders.json")
    today = date.today()
    result: dict[str, dict[str, Any]] = {}
    for item in raw:
        order = dict(item)
        for key in ("paid_days_ago", "delivered_days_ago", "shipped_days_ago"):
            if key in order:
                offset = int(order.pop(key))
                field = key.replace("_days_ago", "_at")
                order[field] = str(today - timedelta(days=offset))
        result[order["order_id"]] = order
    return result


@lru_cache(maxsize=1)
def shipments() -> dict[str, dict[str, Any]]:
    raw = _read("shipments.json")
    today = date.today()
    result: dict[str, dict[str, Any]] = {}
    for item in raw:
        shipment = dict(item)
        shipment["events"] = [
            {
                "time": str(today - timedelta(days=int(event["days_ago"]))),
                "status": event["status"],
                "location": event["location"],
            }
            for event in item["events"]
        ]
        shipment.pop("events_days_ago", None)
        result[shipment["tracking_no"]] = shipment
    return result


@lru_cache(maxsize=1)
def accounts() -> dict[str, dict[str, Any]]:
    raw = _read("accounts.json")
    today = date.today()
    result: dict[str, dict[str, Any]] = {}
    for item in raw:
        account = dict(item)
        login = dict(account.get("login", {}))
        if "last_login_days_ago" in login:
            offset = int(login.pop("last_login_days_ago"))
            login["last_login"] = str(today - timedelta(days=offset))
        account["login"] = login
        result[account["user_id"]] = account
    return result


@lru_cache(maxsize=1)
def payments() -> list[dict[str, Any]]:
    raw = _read("payments.json")
    today = date.today()
    result: list[dict[str, Any]] = []
    for item in raw:
        record = dict(item)
        for key in ("paid_days_ago", "refund_days_ago"):
            if key in record:
                offset = int(record.pop(key))
                field = key.replace("_days_ago", "_at")
                record[field] = str(today - timedelta(days=offset))
        result.append(record)
    return result


@lru_cache(maxsize=1)
def policies() -> dict[str, Any]:
    return _read("policies.json")


def today_str() -> str:
    return str(date.today())
