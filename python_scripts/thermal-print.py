#!/usr/bin/env python3

"""
Print an image on the MXW01 Bluetooth thermal printer (48 mm tape, 384 dots across).
"""

import argparse
import asyncio
import io
import sys
from pathlib import Path
from typing import Optional

try:
    from PIL import Image, UnidentifiedImageError
    import mxw01
except ImportError as e:
    print(f"Error: {e.name} is not installed (run via `my-toolkit thermal-print` or `nix run .#thermal-print`)",
          file=sys.stderr)
    sys.exit(2)

EXIT_OK, EXIT_PRINTER, EXIT_INPUT = 0, 1, 2


class Config:
    """Defaults; every one can be overridden on the command line."""
    PRINTER_NAME = mxw01.DEFAULT_NAME
    INTENSITY = mxw01.DEFAULT_INTENSITY
    RETRIES = 1  # a just-woken printer refuses its first job now and then


def load_image(src: str) -> Image.Image:
    """Read an image from a path, or from stdin when src is '-'."""
    data = sys.stdin.buffer.read() if src == "-" else Path(src).read_bytes()
    return Image.open(io.BytesIO(data))


def print_with_retry(img: Image.Image, copies: int, address: Optional[str], name: str,
                     intensity: int, retries: int) -> Optional[str]:
    """Print; return None on success, else the last error message."""
    err = None
    for attempt in range(retries + 1):
        try:
            asyncio.run(mxw01.print_images([img] * copies, address, intensity, name))
            return None
        except mxw01.PrinterError as e:
            err = str(e)
            if attempt < retries:
                print(f"  retrying: {err}", file=sys.stderr)
    return err


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="thermal-print",
        description="Print an image on the MXW01 Bluetooth thermal printer (48 mm tape, 384 dots across).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  thermal-print label.png                     # image already 384 px wide
  thermal-print label.png --copies 2
  thermal-print label.png --rotate 90         # 272x384 label -> printed across the tape
  thermal-print photo.jpg --fit               # scale + dither anything to 384 wide
  some-tool --png | thermal-print -           # read the image from stdin
  thermal-print label.png --dry-run out.png   # write what would print, no paper

Design images at 8 dots/mm: 384 px is the 48 mm tape width, length is free.
Without --fit an image that is not exactly 384 px wide (after --rotate) is
refused rather than scaled, because scaling ruins small text.

Exit codes: 0 printed, 1 printer problem (not found, refused, stalled),
2 bad input (unreadable image, wrong width).

Before printing: printer on, phone's Fun Print app disconnected (the printer
takes one connection), bluetoothd running with Experimental = true.
Blank output with no error means the roll is in backwards.
        """,
    )
    parser.add_argument("image", help="image file (PNG, JPEG, ...) or - for stdin")
    parser.add_argument("-n", "--copies", type=int, default=1, help="copies (default 1)")
    parser.add_argument("-r", "--rotate", type=int, default=0, choices=[0, 90, 180, 270],
                        help="rotate clockwise before printing")
    parser.add_argument("--fit", action="store_true", help="scale to 384 px wide and dither instead of refusing")
    parser.add_argument("--intensity", type=int, default=Config.INTENSITY,
                        help=f"burn darkness 0-255 (default {Config.INTENSITY:#x})")
    parser.add_argument("--printer", metavar="ADDR", help="Bluetooth address (default: find by name)")
    parser.add_argument("--name", default=Config.PRINTER_NAME,
                        help=f"advertised name to look for (default {Config.PRINTER_NAME})")
    parser.add_argument("--retries", type=int, default=Config.RETRIES, help="retries after a failed job (default 1)")
    parser.add_argument("--dry-run", type=Path, metavar="OUT.png",
                        help="write the printer-ready image here instead of printing")
    args = parser.parse_args()

    if args.copies < 1:
        parser.error("--copies must be at least 1")
    try:
        img = mxw01.prepare(load_image(args.image), args.rotate, args.fit)
    except UnidentifiedImageError:
        print(f"Error: {args.image} is not an image format Pillow recognises", file=sys.stderr)
        return EXIT_INPUT
    except OSError as e:
        print(f"Error: cannot read {args.image}: {e.strerror or e}", file=sys.stderr)
        return EXIT_INPUT
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return EXIT_INPUT

    mm = img.height / 8
    if args.dry_run:
        img.save(args.dry_run)
        print(f"wrote {args.dry_run} ({img.width}x{img.height}, {mm:.0f} mm of tape)")
        return EXIT_OK

    err = print_with_retry(img, args.copies, args.printer, args.name, args.intensity, args.retries)
    if err:
        print(f"Error: {err}", file=sys.stderr)
        return EXIT_PRINTER
    print(f"printed {args.copies} x {mm:.0f} mm")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
