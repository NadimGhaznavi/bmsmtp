"""Select text for one operator command, including its help output."""
import argparse
from functools import partial
import os
from pathlib import Path

from bmsmtp.constants.DText import DText
from bmsmtp.interface.Localizer import Localizer


CATALOGUES = Path(__file__).resolve().parents[1] / "locales"


def command_parser(description, argv):
    # Resolve the preference before argparse can print help and exit.
    selector = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    selector.add_argument("--lang")
    choice, _ = selector.parse_known_args(argv)
    preference = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
                  or os.environ.get("LANG") or "").split(".", 1)[0].split("@", 1)[0]
    localizer = Localizer(CATALOGUES)
    language = localizer.select(explicit=choice.lang if choice.lang is not None else preference)
    text = partial(localizer.text, locale=language)
    parser = argparse.ArgumentParser(description=text(description), allow_abbrev=False)
    parser.add_argument("--lang", help=text(DText.CLI_LANG))
    return parser, text
