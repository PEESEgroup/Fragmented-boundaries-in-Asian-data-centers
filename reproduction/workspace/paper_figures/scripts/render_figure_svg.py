#!/usr/bin/python3
"""Render editable SVG figure artwork to a vector PDF at its publication size."""

import argparse
from pathlib import Path

import cairo
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Rsvg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("width_mm", type=float)
    parser.add_argument("height_mm", type=float)
    parser.add_argument("--title")
    args = parser.parse_args()

    width, height = (72 * dim / 25.4 for dim in (args.width_mm, args.height_mm))
    artwork = Rsvg.Handle.new_from_file(str(args.svg))
    viewport = Rsvg.Rectangle()
    viewport.width, viewport.height = width, height
    surface = cairo.PDFSurface(str(args.pdf), width, height)
    if args.title and hasattr(surface, "set_metadata"):
        surface.set_metadata(cairo.PDF_METADATA_TITLE, args.title)
    artwork.render_document(cairo.Context(surface), viewport)
    surface.finish()


if __name__ == "__main__":
    main()
