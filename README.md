# BirmingHack Check-in & Attendee Monitoring

This repository contains a Python application for managing attendee check-in, tracking venue capacity, and printing badges.

The application uses a webcam to scan QR codes and Data Matrix codes. It interfaces with the Tito API to fetch attendee data and update check-in lists. 

## System Architecture and State Management

The application tracks two attendee states using two separate Tito check-in lists:

1. Registration State (Printed): The first time an attendee is scanned, the application checks them into the Registration list on Tito, then prints a name badge. If the attendee provided a pizza preference, a pizza token is also printed. If printing fails, the attendee still counts as registered and scanning again will not print a badge. Fix the printer, then use reprint mode (`r`). On startup, the application downloads this list to know who is already registered. The application requires internet connectivity to Tito on startup to restore this state.
2. Capacity State (Entry/Exit): Every scan, including the initial registration scan, toggles the attendee's status on the Entry/Exit list in Tito. This tracks how many people are currently inside the venue.

## Hardware Requirements

* A webcam (USB or integrated).
* An ESC/POS-compatible USB receipt printer. The application defaults to the Epson TM-P80 profile.

## Setup and Installation

### 1. Install Dependencies

The application runs on Linux and Windows. Printing on Windows has not been tested with a real printer yet, so print a test badge before relying on it.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then install the required Python version and packages:

    uv sync

Linux USB Permissions: The application requires direct access to USB ports to communicate with the printer. Add your user to the `lp` and `plugdev` groups using the following commands, then log out and log back in:

    sudo usermod -aG lp $USER
    sudo usermod -aG plugdev $USER

Windows USB Driver: Windows normally keeps USB printers to itself, so the application cannot connect to one until you change its driver to WinUSB. Use [Zadig](https://zadig.akeo.ie/), a free tool, to do this once on each Windows computer. You need administrator rights.

1. Plug in the printer and turn it on. Unplug any other USB devices you do not need.
2. Download Zadig and run it. It does not need installing.
3. Select Options, then List All Devices.
4. Select the printer from the drop-down list. Check that it really is the printer, because changing the driver of another device, such as a keyboard, stops that device working.
5. Write down the two codes next to USB ID. You need them in the next section.
6. To the right of the green arrow, select WinUSB. Then click Replace Driver and wait for it to finish.

Things to know about the WinUSB driver:

* Other programs on that computer cannot print to this printer while it uses WinUSB. Other printers are not affected.
* Windows may change the driver back after a restart, an update or unplugging the printer. Print a test badge before each event.
* If the terminal shows `Operation not supported or unimplemented on this platform` when printing, the printer is not using WinUSB. Follow the steps again.
* To go back to the original driver, open Device Manager, right-click the printer and select Uninstall device. Tick the box to remove the driver, click Uninstall, then unplug the printer and plug it back in.

### 2. Printer Configuration

Create a `config.yaml` file in the root directory. Add your printer's USB Vendor ID (`maj`) and Product ID (`min`) in hexadecimal format, starting with `0x`.

* On Linux, use the `lsusb` command in the terminal to find these values.
* On Windows, use the two USB ID codes from Zadig. The first is `maj` and the second is `min`. For example, `04B8 0202` becomes `0x04b8` and `0x0202`.

The file should look like this:

    # config.yaml
    printer:
      maj: "0x04b8"  # Epson Vendor ID example
      min: "0x0202"  # Product ID example

### 3. Tito API Configuration

Copy the `example.env` file to a new file named `.env` in the root directory and replace the placeholders with your event credentials.

Core API credentials are strictly mandatory. If they are missing, the application cannot verify the Hackathons UK Data Sharing Agreement, and all check-ins will be rejected.

Important: Do not copy the placeholders literally. You must replace the `chk_xxxx`, `202X` and `your-...` values with your actual slugs, event year, and secrets.

    # Check-in API Configuration
    TITO_REGISTRATION_LIST_SLUG="chk_xxxx"
    TITO_CHECKIN_LIST_SLUG="chk_xxxx"

    # Core API Configuration
    TITO_ACCOUNT_SLUG="your-tito-account-name"
    TITO_EVENT_SLUG="birminghack-202X"
    TITO_SECRET="your-secret-tito-api-token"

The Registration and Entry/Exit lists each have their own slug. To find one, open your event dashboard on Tito and go to Check-In Lists, select the list, then Check-in Apps, then Web Check-in. The slug is the last part of the URL shown, for example `chk_xxxx`.

Keep both slugs private. The Tito Check-in API has no login, so anyone with a slug can read attendee details and change check-ins.

### 4. Tito Dashboard Custom Questions

The application parses specific custom questions from Tito to print badges, enforce data sharing agreements, and map student IDs. Your Tito event must include questions with these exact titles:

* `What are your preferred pronouns?`
* `What is your pizza preference?`
* `Do you have any dietary restrictions?`
* `What is your Student ID?`
* `Are you fasting?`
* `Hackathons UK Data Sharing Agreement`

Agreement Enforcement: The application will deny entry to any attendee whose response to the Hackathons UK Data Sharing Agreement is not exactly `I agree`.

## Usage and Operations

Run the application:

    uv run main.py

The application will query Tito, map the responses, and open the camera feed. 

### Scanning Codes

Hold a code up to the camera, then take it away as soon as the result appears. A code left in view is scanned again about 4 seconds after the result, which checks the attendee back out.

The application supports two code types:
* Tito Ticket QR Codes: Found in the attendee's ticket email.
* Student ID Data Matrix: Use the Data Matrix code located in the top right corner of the student ID card. The barcodes at the bottom of the card are not supported. Cover them when scanning, as the application may read one first, show `INVALID TICKET` and delay the next scan by a few seconds.

### Keyboard Controls

While the camera window is active, use the following keys to operate the application:

* `q`: Quit the application.
* `p`: Print the pizza summary report. Separates fasting and non-fasting counts.
* `d`: Print the dietary requirement summary report.
* `c`: Print the checked-in capacity summary report.
* `s`: Print a generic security badge.
* `r`: Turn reprint mode on, or off again. `REPRINT MODE` shows on the camera window while it is on. The next valid scan reprints the badge and pizza token (if applicable) and shows `REPRINTED`. It does not register the attendee or change their entry/exit state. If the attendee has not registered yet, nothing prints and the screen shows `NOT REGISTERED`. Scan them again to register them as normal.

Printer Rate Limiting: The `p`, `d`, `c` and `s` keys do nothing if pressed within 3 seconds of the last print (the print job is canceled, not queued). Badges and pizza tokens from scans always print. 

## Development

CI runs these checks on every pull request:

    uv run ruff check
    uv run ruff format --check
    uv run mypy

## Asset Management

Place image assets in the `assets/` directory.

Thermal printers have strict resolution limits. Images must be resized to a maximum width of 576 pixels. You can resize and convert images to a monochrome format using ImageMagick:

    magick original_image.png -resize 576x -monochrome assets/new_image.png
