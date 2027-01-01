"""Fixtures that replace Tito and the printer, so tests need no network or hardware."""

import datetime
import functools
import os
from typing import Any

# main.py reads these on import. Values set here win over a real .env file.
os.environ.update(
    TITO_REGISTRATION_LIST_SLUG="chk_reg",
    TITO_CHECKIN_LIST_SLUG="chk_entry",
    TITO_ACCOUNT_SLUG="account",
    TITO_EVENT_SLUG="event",
    TITO_SECRET="secret",
)

import pytest
import requests
from escpos.printer import Dummy  # type: ignore

import printer

# main.py connects to the printer in config.yaml on import. Stop it using a real one.
printer.init_printer = lambda maj, min: None

import main

QUESTIONS = {
    "pronouns": "What are your preferred pronouns?",
    "pizza": "What is your pizza preference?",
    "dietary": "Do you have any dietary restrictions?",
    "student-id": "What is your Student ID?",
    "fasting": "Are you fasting?",
    "huk": "Hackathons UK Data Sharing Agreement",
}


class FakeTito:
    """Holds tickets, answers and check-ins, and answers the requests main.py makes."""

    def __init__(self) -> None:
        self.tickets: list[dict[str, Any]] = []
        self.answers: dict[str, list[dict[str, Any]]] = {slug: [] for slug in QUESTIONS}
        self.checkins: dict[str, list[dict[str, Any]]] = {"chk_reg": [], "chk_entry": []}
        self.offline = False

    def add_ticket(self, t_id: int, name: str, **answers: str) -> None:
        first, last = name.split()
        self.tickets.append({
            "id": t_id,
            "slug": f"ti_{t_id}",
            "reference": f"REF-{t_id}",
            "first_name": first,
            "last_name": last,
            "release_title": "Hacker",
        })
        for question, response in {"huk": "I agree", **answers}.items():
            self.answers[question.replace("_", "-")].append({"ticket_id": t_id, "response": response})

    def add_checkin(self, list_slug: str, t_id: int, created_at: str = "", deleted_at: str | None = None) -> str:
        uuid = f"{list_slug}-{len(self.checkins[list_slug])}"
        self.checkins[list_slug].append(
            {"uuid": uuid, "ticket_id": t_id, "created_at": created_at, "deleted_at": deleted_at}
        )
        return uuid

    def active(self, list_slug: str) -> list[int]:
        return [c["ticket_id"] for c in self.checkins[list_slug] if not c["deleted_at"]]

    def request(self, method: str, url: str, json: Any = None, **_: Any) -> requests.Response:
        if self.offline:
            raise requests.ConnectionError("offline")
        parts = url.split("?")[0].split("/")
        body: Any = None
        if method == "GET" and parts[-1] == "tickets":
            body = self.tickets
        elif method == "GET" and parts[-1] == "questions":
            body = {"questions": [{"slug": slug, "title": title} for slug, title in QUESTIONS.items()]}
        elif method == "GET" and parts[-1] == "answers":
            body = {"answers": self.answers[parts[-2]]}
        elif method == "GET" and parts[-1] == "checkins":
            body = self.checkins[parts[-2]]
        elif method == "POST" and parts[-1] == "checkins":
            reference = json["checkin"]["ticket_reference"]
            t_id = next(t["id"] for t in self.tickets if t["reference"] == reference)
            body = {"uuid": self.add_checkin(parts[-2], t_id)}
        elif method == "DELETE" and parts[-2] == "checkins":
            checkin = next(c for c in self.checkins[parts[-3]] if c["uuid"] == parts[-1])
            checkin["deleted_at"] = "now"
        else:
            raise AssertionError(f"Unexpected request: {method} {url}")
        response = requests.Response()
        response.status_code = 200
        response.json = lambda **_: body  # type: ignore[method-assign]
        return response


@pytest.fixture
def tito(monkeypatch: pytest.MonkeyPatch) -> FakeTito:
    fake = FakeTito()
    for method in ("get", "post", "delete"):
        monkeypatch.setattr(requests, method, functools.partial(fake.request, method.upper()))
    return fake


@pytest.fixture(autouse=True)
def paper(monkeypatch: pytest.MonkeyPatch) -> Dummy:
    """Print to memory. `paper.output` is everything printed so far."""
    dummy = Dummy()
    monkeypatch.setattr(printer, "p", dummy)
    monkeypatch.setattr(printer, "last_print_time", datetime.datetime.min)
    return dummy


@pytest.fixture
def tracker(tito: FakeTito) -> main.AttendeeTracker:
    """A tracker for an event with three attendees, none of them registered yet."""
    tito.add_ticket(1, "Ada One", pizza="Veggie", pronouns="she/her", student_id="1234567")
    tito.add_ticket(2, "Bob Two", pizza="Veggie", fasting="Yes", dietary="No nuts")
    tito.add_ticket(3, "Cat Three")
    tracker = main.AttendeeTracker()
    tracker.initialize_data()
    return tracker
