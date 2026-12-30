"""Gives the command reference what the command line interface knows about itself."""

import argparse
from collections.abc import Iterator
from functools import partial
from typing import TYPE_CHECKING

from slimify.cli import build_parser

if TYPE_CHECKING:
    from zensical.extensions.macros import MacroEnv


def define_env(env: "MacroEnv") -> None:
    """Make the parser and its commands available. Zensical calls this for the page."""
    parser = build_parser()
    [commands] = [
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    for command in commands.choices.values():
        # Otherwise the terminal that builds the site decides on these.
        command.formatter_class = partial(argparse.HelpFormatter, width=80)
        command.color = False
    env.variables["parser"] = parser
    env.variables["commands"] = commands.choices.values()
    env.macro(tables)


def tables(command: argparse.ArgumentParser) -> Iterator[tuple[str, dict[str, str]]]:
    """Yield the title of each group of arguments, with the help for each of them."""
    formatter = command._get_formatter()
    for group in command._action_groups:
        rows = {
            formatter._format_action_invocation(action): formatter._expand_help(action)
            for action in group._group_actions
            if action.dest != "help"
        }
        if rows:
            yield str(group.title).capitalize(), rows
