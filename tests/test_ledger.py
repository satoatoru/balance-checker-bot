import json

import pytest

from balance_bot import ledger
from balance_bot.storage import JsonStore

CTX = {"chat_id": "1", "by_user": "tester"}


def test_first_received_sets_balance():
    rec = ledger.new_record("Anna")
    entry = ledger.apply_received(rec, 1000, **CTX)
    assert (rec["initial"], rec["balance"]) == (1000, 1000)
    assert entry["old_balance"] is None


def test_next_received_adds_to_both():
    rec = ledger.new_record("Anna")
    ledger.apply_received(rec, 1000, **CTX)
    ledger.apply_received(rec, 500, **CTX)
    assert (rec["initial"], rec["balance"]) == (1500, 1500)


def test_expense_reduces_balance_and_tracks_spent():
    rec = ledger.new_record("Anna")
    ledger.apply_received(rec, 1000, **CTX)
    ledger.apply_expense(rec, -300, "lunch", **CTX)
    assert rec["balance"] == 700
    assert ledger.total_spent(rec) == 300


def test_expense_without_balance_raises():
    with pytest.raises(ledger.BalanceNotSet):
        ledger.apply_expense(ledger.new_record("Anna"), -100, "", **CTX)


def test_undo_expense():
    rec = ledger.new_record("Anna")
    ledger.apply_received(rec, 1000, **CTX)
    ledger.apply_expense(rec, -300, "", **CTX)
    ledger.undo_last(rec)
    assert rec["balance"] == 1000
    assert len(rec["history"]) == 1


def test_undo_top_up_restores_initial_too():
    rec = ledger.new_record("Anna")
    ledger.apply_received(rec, 1000, **CTX)
    ledger.apply_received(rec, 500, **CTX)
    ledger.undo_last(rec)
    assert (rec["initial"], rec["balance"]) == (1000, 1000)


def test_undo_first_received_clears_balance():
    rec = ledger.new_record("Anna")
    ledger.apply_received(rec, 1000, **CTX)
    ledger.undo_last(rec)
    assert (rec["initial"], rec["balance"]) == (None, None)


def test_undo_on_empty_history():
    assert ledger.undo_last(ledger.new_record("Anna")) is None


def test_find_by_name():
    data = {
        "1": ledger.new_record("Anna Petrova"),
        "2": ledger.new_record("Ivan"),
    }
    assert ledger.find_by_name(data, "ivan")[0] == "2"
    assert ledger.find_by_name(data, "Anna")[0] == "1"
    assert ledger.find_by_name(data, "Maria") is None


def test_find_by_username():
    data = {"1": ledger.new_record("Anna", username="anna_p")}
    assert ledger.find_by_username(data, "@Anna_P")[0] == "1"
    assert ledger.find_by_username(data, "nobody") is None


def test_named_user_id():
    assert ledger.named_user_id("Anna  Petrova") == "named_anna_petrova"


def test_store_roundtrip_and_backup(tmp_path):
    store = JsonStore(tmp_path / "data" / "balances.json")
    assert store.load() == {}

    store.save({"1": {"name": "Анна"}})
    store.save({"1": {"name": "Анна"}, "2": {"name": "Иван"}})

    assert set(store.load()) == {"1", "2"}
    backup = json.loads((tmp_path / "data" / "balances.json.bak").read_text("utf-8"))
    assert set(backup) == {"1"}


def test_store_survives_corrupted_file(tmp_path):
    path = tmp_path / "balances.json"
    path.write_text("{not json", encoding="utf-8")
    assert JsonStore(path).load() == {}
