import datetime as dt
import math
import textwrap
from functools import partial, wraps
from itertools import zip_longest
from typing import Protocol
lazy from collections.abc import Callable

from escpos.printer import Dummy, Usb, Win32Raw  # type: ignore[import-untyped]
lazy from PIL import Image

PROFILE: str = "TM-P80"


class Printer(Protocol):
    def _raw(self, msg: bytes) -> None: ...
    def close(self) -> None: ...


last_print_time: dt.datetime = dt.datetime.now() - dt.timedelta(seconds=10)
print_delay_seconds: int = 3
LINE_WIDTH: int = 48  # characters per line at normal text size

p = Dummy(profile=PROFILE)  # builds each printout in memory
connect: Callable[[], Printer] | None = None
connection: Printer | None = None


def can_print() -> bool:
    return (dt.datetime.now() - last_print_time).total_seconds() >= print_delay_seconds


def init_printer(vendor_id: int, product_id: int) -> None:
    global connect
    connect = partial(Usb, vendor_id, product_id, 0, profile=PROFILE)


def init_windows_printer(name: str) -> None:
    global connect
    connect = partial(Win32Raw, name, profile=PROFILE)
    if name not in Win32Raw(name).printers:
        msg = f"Windows has no printer called {name!r}"
        raise ValueError(msg)


def send(data: bytes) -> None:
    global connection
    if connect is None:
        return
    printer = connection or connect()
    connection = None  # if this print fails, the next one reconnects
    try:
        printer._raw(data)  # noqa: SLF001
    except Exception:
        printer.close()
        raise
    if isinstance(printer, Win32Raw):
        printer.close()  # Windows only finishes a print job when it is closed
    else:
        connection = printer  # reconnecting resets a USB printer, which could cut off the last printout


def print_job[**P](build: Callable[P, None]) -> Callable[P, None]:
    """Build the whole printout before sending it, so an error while building it prints nothing."""

    @wraps(build)
    def run(*args: P.args, **kwargs: P.kwargs) -> None:
        global p, last_print_time
        p = Dummy(profile=PROFILE)
        build(*args, **kwargs)
        if p.output:
            send(p.output)
            last_print_time = dt.datetime.now()

    return run


def print_columns(items: list[str], align: list[str]) -> None:
    """Print items side by side in equal columns, wrapping long text and cutting words wider than a column."""
    width = LINE_WIDTH // len(items)
    columns = [textwrap.wrap(item, width, break_long_words=False) for item in items]
    for row in zip_longest(*columns, fillvalue=""):
        cells = [cell if len(cell) <= width else cell[: width - 1] + "." for cell in row]
        p.textln("".join(c.rjust(width) if a == "right" else c.ljust(width) for c, a in zip(cells, align, strict=True)))


@print_job
def test_print() -> None:
    if not can_print():
        print("Print canceled: Too soon since last print.")
        return
    p.image("assets/tex.png", center=True)
    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_dietary_summary(dietary_counts: list[tuple[str, str, str]]) -> None:
    if not can_print():
        print("Print canceled: Too soon since last print.")
        return
    p.linedisplay_clear()
    p.set(align="center", bold=True, custom_size=True, width=3, height=3)
    p.textln("Dietary Summary")

    for name, dietary, pizza in dietary_counts:
        p.set(align="left", bold=False, normal_textsize=True)
        print_columns([name, dietary, pizza], align=["left", "left", "right"])

    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_pizza_summary(
    pizza_counts: dict[str, int],
    dietary_counts: dict[str, int],
    fasting_counts: dict[str, int],
    total_counts: dict[str, int],
) -> None:
    # for pizza sections, columns to show pizza type, count of attendees and number of pizzas
    if not can_print():
        print("Print canceled: Too soon since last print.")
        return
    p.linedisplay_clear()
    p.set(align="center", bold=True, custom_size=True, width=3, height=3)
    p.textln("Summary (Totals)")
    p.ln()
    p.set(align="left", bold=False, normal_textsize=True)
    print_columns(["Pizza Type", "Attendees", "Pizzas", "Slices"], align=["left", "right", "right", "right"])
    for pizza_type, count in total_counts.items():
        # Add the two sections' pizzas, as fasting and non-fasting are ordered separately
        pizzas = sum(math.ceil((counts.get(pizza_type, 0) * 4) / 12) for counts in (pizza_counts, fasting_counts))
        print_columns([pizza_type, str(count), str(pizzas), str(count * 4)], align=["left", "right", "right", "right"])
    p.ln()
    p.text("Total: " + str(sum(total_counts.values())))
    p.ln()

    p.set(align="center", bold=True, custom_size=True, width=2, height=2)
    p.textln("Summary (Non-Fasting)")
    p.set(align="left", bold=False, normal_textsize=True)
    print_columns(["Pizza Type", "Attendees", "Pizzas", "Slices"], align=["left", "right", "right", "right"])
    for pizza_type, count in pizza_counts.items():
        print_columns(
            [pizza_type, str(count), str(math.ceil((count * 4) / 12)), str(count * 4)],
            align=["left", "right", "right", "right"],
        )
    p.ln()
    p.text("Total: " + str(sum(pizza_counts.values())))

    p.ln()
    p.ln()
    p.set(align="center", bold=True, custom_size=True, width=2, height=2)
    p.text("Fasting Summary")
    p.ln()
    p.set(align="left", bold=False, normal_textsize=True)
    print_columns(["Pizza Type", "Attendees", "Pizzas", "Slices"], align=["left", "right", "right", "right"])
    for pizza_type, count in fasting_counts.items():
        print_columns(
            [pizza_type, str(count), str(math.ceil((count * 4) / 12)), str(count * 4)],
            align=["left", "right", "right", "right"],
        )

    p.text("Total: " + str(sum(fasting_counts.values())))

    p.ln()
    p.ln()
    p.set(align="center", bold=True, custom_size=True, width=2, height=2)
    p.text("Allergy Summary")
    p.ln()
    p.set(align="left", bold=False, normal_textsize=True)
    for dietary_req, count in dietary_counts.items():
        print_columns([dietary_req, str(count)], align=["left", "right"])

    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_pass(
    name_image: str | Image.Image, pronouns_image: str | Image.Image, reference: str, ticket_type: str, slug: str
) -> None:
    # No print delay check on badges or tokens: skipping one would leave an attendee without it
    p.linedisplay_clear()
    p.image("assets/birminghack-logo-raster-bw-rs.png", center=True)
    p.ln()
    p.ln()
    p.image(name_image, center=True)
    p.image(pronouns_image, center=True)
    p.set(align="left", bold=False, custom_size=True, width=2, height=2)
    p.ln()
    p.qr(slug, size=10, center=True)
    p.set(align="left", bold=True, normal_textsize=True)
    print_columns(["Reference", reference], align=["left", "right"])
    print_columns(["Type", ticket_type], align=["left", "right"])
    p.set(align="left", bold=False, normal_textsize=True)
    p.ln()
    p.textln("By attending this event you agree to the")
    p.textln("birmingHack Code of Conduct:")
    p.set(align="right", bold=False, normal_textsize=True)
    p.textln("birminghack.com/conduct")
    p.set(align="left", bold=False, normal_textsize=True)
    p.ln()
    p.textln("Please wear your attendee pass at all times.")
    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_food(issued_to: str, pizza_type: str, group: str, d_req: str | None = None) -> None:
    p.linedisplay_clear()
    p.ln()
    p.set(align="center", bold=True, custom_size=True, width=3, height=3, smooth=True)
    p.textln("Pizza Token")
    p.ln()
    p.set(align="left", bold=False, normal_textsize=True)
    p.textln("Exchange me for pizza!")
    p.image("assets/pizza.png", center=True)
    p.ln()
    p.set(align="left", bold=True, normal_textsize=True)
    print_columns(["Group", group], align=["left", "right"])
    print_columns(["Pizza Type", pizza_type], align=["left", "right"])
    print_columns(["Issued To", issued_to], align=["left", "right"])
    p.ln()
    if d_req:
        p.set(align="left", bold=False, custom_size=True, width=2, height=2, invert=True)
        p.textln("Dietary Requirement")
        p.ln()
        p.set(align="left", bold=False, normal_textsize=True, invert=False)
        p.textln(d_req)

    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_security_badge() -> None:
    if not can_print():
        print("Print canceled: Too soon since last print.")
        return
    p.linedisplay_clear()
    p.image("assets/birminghack-logo-raster-bw-rs.png", center=True)
    p.ln()
    p.set(align="center", bold=True, custom_size=True, width=3, height=3)
    p.textln("Security")
    p.ln()
    p.set(bold=False, normal_textsize=True)
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()


@print_job
def print_checked_in_summary(summary: dict[str, dict[str, int]]) -> None:
    if not can_print():
        print("Print canceled: Too soon since last print.")
        return
    total_checked_in: int = 0
    p.linedisplay_clear()
    p.image("assets/birminghack-logo-raster-bw-rs.png", center=True)
    p.ln()
    p.set(align="center", bold=True, custom_size=True, width=3, height=3)
    p.textln("Checked In")
    p.ln()
    p.set(align="left", bold=False, normal_textsize=True)
    for category, counts in summary.items():
        p.set(align="center", bold=True, custom_size=True, width=2, height=2)
        p.textln(category)
        p.set(align="left", bold=False, normal_textsize=True)
        for item, count in counts.items():
            print_columns([item, str(count)], align=["left", "right"])
            if "checked_in" in item:
                total_checked_in += count
        p.ln()
    p.ln()

    p.set(align="center", bold=True, custom_size=True, width=2, height=2)
    p.textln(f"Total Checked In: {total_checked_in}")
    p.set(bold=False, normal_textsize=True)
    p.ln()
    p.textln("Printed: " + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    p.cut()
