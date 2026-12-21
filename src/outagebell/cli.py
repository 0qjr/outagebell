import argparse
import os
import sys
from collections.abc import Sequence
from getpass import getpass

from werkzeug.security import generate_password_hash

from outagebell import __version__
from outagebell.server import run_local_server
from outagebell.translation import LANGUAGES, detect_system_language, translate

MINIMUM_PASSWORD_LENGTH = 10


def select_language(arguments: Sequence[str]) -> str:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--lang", choices=LANGUAGES)
    known, _ = parser.parse_known_args(arguments)
    configured = os.environ.get("OUTAGEBELL_LANGUAGE")
    if known.lang:
        return known.lang
    return configured if configured in LANGUAGES else detect_system_language()


def add_language_option(parser: argparse.ArgumentParser, language: str) -> None:
    parser.add_argument(
        "--lang", choices=LANGUAGES, default=language, help=translate(language, "cli_lang_help")
    )


def build_parser(language: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="outagebell", description=translate(language, "cli_description")
    )
    parser.add_argument("--version", action="version", version=f"outagebell {__version__}")
    add_language_option(parser, language)
    commands = parser.add_subparsers(dest="command", required=True)
    hash_parser = commands.add_parser("hash-password", help=translate(language, "cli_hash_help"))
    add_language_option(hash_parser, language)
    run_parser = commands.add_parser("run", help=translate(language, "cli_run_help"))
    add_language_option(run_parser, language)
    run_parser.add_argument(
        "--host", default="127.0.0.1", help=translate(language, "cli_host_help")
    )
    run_parser.add_argument(
        "--port", type=int, default=8000, help=translate(language, "cli_port_help")
    )
    run_parser.add_argument(
        "--debug", action="store_true", help=translate(language, "cli_debug_help")
    )
    return parser


def print_password_hash(language: str) -> int:
    password = getpass(translate(language, "cli_password_prompt"))
    if len(password) < MINIMUM_PASSWORD_LENGTH:
        message = translate(language, "cli_password_short", minimum=MINIMUM_PASSWORD_LENGTH)
        print(message, file=sys.stderr)
        return 2
    if getpass(translate(language, "cli_password_confirm")) != password:
        print(translate(language, "cli_password_mismatch"), file=sys.stderr)
        return 2
    print(generate_password_hash(password))
    return 0


def main(arguments: Sequence[str] | None = None) -> int:
    given = sys.argv[1:] if arguments is None else arguments
    language = select_language(given)
    options = build_parser(language).parse_args(given)
    if options.command == "hash-password":
        return print_password_hash(language)
    run_local_server(language, options.host, options.port, options.debug)
    return 0
