"""
mxw01.py — driver for the MXW01 Bluetooth LE thermal printer ("Fun Print" app).

Protocol only: no images are designed here. Hand it 384-dot-wide images and it
prints them. Used by thermal-print.py; import it to print from other scripts.

The printer
  384 dots per row (48 mm at 8 dots/mm), monochrome, any length along the tape.
  Protocol from community reverse-engineering, confirmed on a real unit:

    AE01 (write)   control frames  22 21 <cmd> 00 <len16 LE> <payload> <crc8> FF
    AE02 (notify)  replies, same framing
    AE03 (write)   raw bitmap rows, 48 bytes/row, LSB = leftmost dot, 1 = black

  One job: A1 status -> A2 intensity -> A9 print request (reply byte 6 == 0:
  accepted) -> rows on AE03 -> AD flush -> AA notification: done.

Connecting (the part that took the time)
  The printer advertises flags 0x0a and never says "BR/EDR not supported", so a
  plain BlueZ Device1.Connect() pages it over classic Bluetooth and times out.
  _connect_le() forces an LE connection with Adapter1.ConnectDevice, a method
  that only exists when bluetoothd runs with Experimental = true
  (NixOS: hardware.bluetooth.settings.General.Experimental = true).
  The printer takes one connection: close the phone's Fun Print app or turn the
  phone's Bluetooth off first.

Known gaps
  The A1 status reply is not decoded (battery, paper, lid). A refused job
  (A9 reply byte 6 != 0) has been seen with a low battery and with the printer
  just woken; a backwards roll prints blank labels with no error at all.
"""
import asyncio
import subprocess
from typing import List, Optional

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError
from PIL import Image

ROW_DOTS = 384
ROW_BYTES = ROW_DOTS // 8
DEFAULT_NAME = "MXW01"
DEFAULT_INTENSITY = 0x5D

_UUID = "0000{}-0000-1000-8000-00805f9b34fb"
CTRL, NOTIFY, DATA = (_UUID.format(c) for c in ("ae01", "ae02", "ae03"))

CMD_STATUS, CMD_INTENSITY, CMD_PRINT, CMD_FLUSH, EVT_DONE = 0xA1, 0xA2, 0xA9, 0xAD, 0xAA


class PrinterError(Exception):
    """Anything that stops a print: not found, cannot connect, refused, stalled."""


def crc8(data: bytes) -> int:
    """CRC-8, polynomial 0x07, init 0 (CRC-8/SMBUS) — over the payload only."""
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def frame(cmd: int, payload: bytes) -> bytes:
    """Wrap a payload in the printer's control framing."""
    n = len(payload)
    return bytes([0x22, 0x21, cmd, 0x00, n & 0xFF, n >> 8]) + payload + bytes([crc8(payload), 0xFF])


def pack_rows(img: Image.Image) -> bytes:
    """A 384-dot-wide image -> the printer's row bytes (dark pixel = burned dot)."""
    if img.width != ROW_DOTS:
        raise ValueError(f"image is {img.width} dots wide; the printer row is {ROW_DOTS}")
    px = img.convert("1").load()
    out = bytearray()
    for y in range(img.height):
        for xb in range(ROW_BYTES):
            b = 0
            for bit in range(8):
                if px[xb * 8 + bit, y] == 0:
                    b |= 1 << bit
            out.append(b)
    return bytes(out)


def prepare(img: Image.Image, rotate: int = 0, fit: bool = False) -> Image.Image:
    """Turn any image into a printable one: rotate (degrees clockwise), then check width.

    Without fit, an image that does not come out exactly 384 dots wide is refused
    rather than scaled: scaling a label designed at 8 dots/mm turns thin text to
    mush. With fit, it is scaled to 384 dots wide and dithered — fine for photos
    and screenshots, not for small text.
    """
    if img.mode in ("RGBA", "LA", "P"):
        # Transparent pixels would otherwise turn black: put them on white paper.
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, rgba)
    out = img.convert("L").rotate(-rotate, expand=True) if rotate % 360 else img.convert("L")
    if out.width != ROW_DOTS:
        if not fit:
            raise ValueError(
                f"image is {out.width} dots wide after rotation; the printer row is exactly {ROW_DOTS}. "
                f"Render it at {ROW_DOTS} px wide, rotate it with --rotate, or pass --fit to scale it."
            )
        h = max(1, round(out.height * ROW_DOTS / out.width))
        out = out.resize((ROW_DOTS, h), Image.LANCZOS)
    return out.convert("1")


async def find_printer(address: Optional[str] = None, name: str = DEFAULT_NAME, timeout: float = 10):
    """Find the printer by address, or else by its advertised name."""
    if address:
        dev = await BleakScanner.find_device_by_address(address, timeout=timeout)
    else:
        dev = await BleakScanner.find_device_by_filter(lambda d, ad: (d.name or ad.local_name or "") == name,
                                                       timeout=timeout)
    if dev is None:
        target = address or f"named {name!r}"
        raise PrinterError(f"no printer {target} is advertising — is it on, and is the phone app disconnected?")
    return dev


def _connect_le(address: str) -> None:
    """Make BlueZ connect over LE (see the module docstring for why)."""
    subprocess.run(["bluetoothctl", "remove", address], capture_output=True)
    subprocess.run(
        ["busctl", "call", "org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1", "ConnectDevice",
         "a{sv}", "2", "Address", "s", address, "AddressType", "s", "public"],
        check=True, capture_output=True,
    )


async def print_images(images: List[Image.Image], address: Optional[str] = None,
                       intensity: int = DEFAULT_INTENSITY, name: str = DEFAULT_NAME) -> None:
    """Print each 384-dot-wide image as its own job, in one BLE session."""
    try:
        await _print_images(images, address, intensity, name)
    except BleakError as e:
        hint = " — turn this computer's Bluetooth on (rfkill unblock bluetooth; bluetoothctl power on)" if "adapter" in str(e).lower() else ""
        raise PrinterError(f"Bluetooth: {e}{hint}")


async def _print_images(images: List[Image.Image], address: Optional[str], intensity: int, name: str) -> None:
    dev = await find_printer(address, name)
    try:
        _connect_le(dev.address)
    except FileNotFoundError as e:
        raise PrinterError(f"{e.filename} not found — needs bluez (bluetoothctl) and systemd (busctl)")
    except subprocess.CalledProcessError as e:
        raise PrinterError(f"LE connect failed (needs bluetoothd Experimental=true): {e.stderr.decode().strip()}")

    replies: "asyncio.Queue[bytes]" = asyncio.Queue()
    async with BleakClient(dev, timeout=20) as c:
        await c.start_notify(NOTIFY, lambda _, d: replies.put_nowait(bytes(d)))

        async def await_reply(cmd: int, timeout: float) -> bytes:
            while True:
                r = await asyncio.wait_for(replies.get(), timeout)
                if len(r) > 2 and r[2] == cmd:
                    return r

        async def control(cmd: int, payload: bytes, reply: Optional[int] = None,
                          timeout: float = 5.0) -> Optional[bytes]:
            await c.write_gatt_char(CTRL, frame(cmd, payload), response=False)
            return await await_reply(reply, timeout) if reply is not None else None

        try:
            await control(CMD_STATUS, b"\x00", reply=CMD_STATUS)
            await control(CMD_INTENSITY, bytes([intensity]))
            for img in images:
                rows = pack_rows(img)
                lines = img.height
                r = await control(CMD_PRINT, bytes([lines & 0xFF, lines >> 8, 0x30, 0x00]), reply=CMD_PRINT)
                if r is None or len(r) < 7 or r[6] != 0:
                    raise PrinterError(
                        f"printer refused the job ({r.hex(' ') if r else 'no reply'}): out of paper, lid open, "
                        "low battery, or just woken — retry once, then charge it"
                    )
                for i in range(0, len(rows), ROW_BYTES * 4):
                    await c.write_gatt_char(DATA, rows[i:i + ROW_BYTES * 4], response=False)
                    await asyncio.sleep(0.015)
                await control(CMD_FLUSH, b"\x00")
                await await_reply(EVT_DONE, timeout=30)
        except asyncio.TimeoutError:
            raise PrinterError("printer stopped answering mid-job")
