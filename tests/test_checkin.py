import pytest
import requests
from conftest import FakeTito
from escpos.printer import Dummy  # type: ignore

import main
import printer


def test_first_scan_registers_checks_in_and_prints(
    tracker: main.AttendeeTracker, tito: FakeTito, paper: Dummy
) -> None:
    assert tracker.process_qr_code("ti_1") == "REGISTERED & CHECKED IN: Ada One"
    assert tito.active("chk_reg") == [1]
    assert tito.active("chk_entry") == [1]
    assert b"REF-1" in paper.output
    assert paper.output.count(b"Pizza Token") == 1


def test_no_pizza_token_without_a_preference(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    tracker.process_qr_code("ti_3")
    assert b"REF-3" in paper.output
    assert b"Pizza Token" not in paper.output


def test_later_scans_toggle_entry_without_printing(
    tracker: main.AttendeeTracker, tito: FakeTito, paper: Dummy
) -> None:
    tracker.process_qr_code("ti_1")
    printed = paper.output
    assert tracker.process_qr_code("ti_1") == "CHECKED OUT: Ada One"
    assert tito.active("chk_entry") == []
    assert tracker.process_qr_code("ti_1") == "CHECKED IN: Ada One"
    assert tito.active("chk_reg") == [1]
    assert paper.output == printed


def test_student_id_finds_the_ticket(tracker: main.AttendeeTracker) -> None:
    assert tracker.process_qr_code("1234567") == "REGISTERED & CHECKED IN: Ada One"


def test_unknown_code_is_refused(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    assert tracker.process_qr_code("nope") == "INVALID TICKET: nope"
    assert paper.output == b""


def test_entry_is_refused_without_the_huk_agreement(tito: FakeTito, paper: Dummy) -> None:
    tito.add_ticket(4, "Dan Four", huk="I do not agree")
    tracker = main.AttendeeTracker()
    tracker.initialize_data()
    assert tracker.process_qr_code("ti_4") == "HUK AGREEMENT REQUIRED"
    assert tito.active("chk_reg") == []
    assert paper.output == b""


def test_failed_registration_prints_nothing_and_can_be_retried(
    tracker: main.AttendeeTracker, tito: FakeTito, paper: Dummy
) -> None:
    tito.offline = True
    assert tracker.process_qr_code("ti_1") == "REGISTRATION ERROR"
    assert paper.output == b""
    tito.offline = False
    assert tracker.process_qr_code("ti_1") == "REGISTERED & CHECKED IN: Ada One"


def test_printer_fault_does_not_stop_check_in(
    tracker: main.AttendeeTracker, tito: FakeTito, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise OSError("out of paper")

    monkeypatch.setattr(printer, "print_pass", broken)
    assert tracker.process_qr_code("ti_1") == "REGISTERED & (PRINTER ERROR) CHECKED IN: Ada One"
    assert tito.active("chk_reg") == [1]


def test_restart_restores_state_and_pizza_groups(tito: FakeTito, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "PIZZA_GROUP_SIZE", 2)
    for t_id in range(1, 5):
        tito.add_ticket(t_id, f"Person {t_id}", pizza="Veggie")
    # Tito's order differs from the order people registered in, and ticket 4's check-in was deleted
    tito.add_checkin("chk_reg", 3, created_at="2026-01-01T10:03:00")
    tito.add_checkin("chk_reg", 1, created_at="2026-01-01T10:01:00")
    tito.add_checkin("chk_reg", 2, created_at="2026-01-01T10:02:00")
    tito.add_checkin("chk_reg", 4, created_at="2026-01-01T10:00:00", deleted_at="2026-01-01T10:00:30")
    tito.add_checkin("chk_entry", 2)

    tracker = main.AttendeeTracker()
    tracker.initialize_data()

    tickets = tracker.tickets_by_id
    assert [tickets[i].pizza_group for i in range(1, 5)] == [1, 1, 2, None]
    assert [tickets[i].has_registered for i in range(1, 5)] == [True, True, True, False]
    assert [tickets[i].is_checked_in for i in range(1, 5)] == [False, True, False, False]
    tracker.process_qr_code("ti_4")
    assert tickets[4].pizza_group == 2


def test_reprint_only_prints(tracker: main.AttendeeTracker, tito: FakeTito, paper: Dummy) -> None:
    tracker.process_qr_code("ti_1")
    group = tracker.tickets_by_id[1].pizza_group
    tracker.reprint = True
    assert tracker.process_qr_code("ti_1") == "REPRINTED: Ada One"
    assert paper.output.count(b"REF-1") == 2
    assert paper.output.count(b"Pizza Token") == 2
    assert tracker.tickets_by_id[1].pizza_group == group
    assert tito.active("chk_entry") == [1]
    assert not tracker.reprint


def test_reprint_is_refused_before_registration(
    tracker: main.AttendeeTracker, tito: FakeTito, paper: Dummy
) -> None:
    tracker.reprint = True
    assert tracker.process_qr_code("ti_1") == "NOT REGISTERED: Ada One"
    assert tito.active("chk_reg") == []
    assert paper.output == b""


def test_startup_stops_if_tito_is_unreachable(tito: FakeTito) -> None:
    tito.offline = True
    with pytest.raises(SystemExit):
        main.AttendeeTracker().initialize_data()


def test_network_is_faked(tito: FakeTito) -> None:
    with pytest.raises(AssertionError, match="Unexpected request"):
        requests.get("https://example.com")
