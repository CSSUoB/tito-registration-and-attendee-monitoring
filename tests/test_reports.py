import datetime

from escpos.printer import Dummy  # type: ignore

import main
import printer


def rows(output: bytes, first_word: str) -> list[list[str]]:
    """The printed table rows that start with `first_word`, split into columns."""
    lines = output.decode("latin-1").splitlines()
    return [line[line.index(first_word):].split() for line in lines if first_word in line]


def test_pizza_report_rounds_up_and_adds_both_sections(paper: Dummy) -> None:
    # 4 slices each, 12 to a pizza: 4 people need 2 pizzas, and 1 fasting person needs 1 more
    printer.print_pizza_summary({"Veggie": 4}, {"Nuts": 2}, {"Veggie": 1}, {"Veggie": 5})
    assert rows(paper.output, "Veggie") == [
        ["Veggie", "5", "3", "20"],
        ["Veggie", "4", "2", "16"],
        ["Veggie", "1", "1", "4"],
    ]
    assert rows(paper.output, "Nuts") == [["Nuts", "2"]]


def test_pizza_report_counts_registered_attendees(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    tracker.process_qr_code("ti_1")
    tracker.process_qr_code("ti_2")
    printed = len(paper.output)
    printer.last_print_time = datetime.datetime.min
    tracker.print_pizza_data()
    assert rows(paper.output[printed:], "Veggie") == [
        ["Veggie", "2", "2", "8"],
        ["Veggie", "1", "1", "4"],
        ["Veggie", "1", "1", "4"],
    ]


def test_dietary_report_lists_the_attendee(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    tracker.mark_registered(tracker.tickets_by_id[2])
    tracker.print_dietary()
    assert rows(paper.output, "Bob Two") == [["Bob", "Two", "No", "nuts", "Veggie"]]


def test_capacity_report_counts_people_inside(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    for code in ("ti_1", "ti_2", "ti_2"):  # the second scan of ticket 2 checks them out
        tracker.process_qr_code(code)
    printer.last_print_time = datetime.datetime.min
    tracker.print_checked_in()
    assert rows(paper.output, "registered") == [["registered", "2"]]
    assert rows(paper.output, "checked_in") == [["checked_in", "1"]]
    assert b"Total Checked In: 1" in paper.output


def test_reports_are_rate_limited_but_badges_are_not(tracker: main.AttendeeTracker, paper: Dummy) -> None:
    printer.print_security_badge()
    printed = paper.output
    printer.print_security_badge()
    assert paper.output == printed
    tracker.process_qr_code("ti_1")
    assert b"REF-1" in paper.output
    assert b"Pizza Token" in paper.output
