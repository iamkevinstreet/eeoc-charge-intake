########################################################################
#                                                                      #
#                backend/src/eeoc_intake/evals/gate.py                 #
#                                                                      #
########################################################################
"""
Author:            Kevin Street
Created on:        2026-12-24
Last modified on:  2026-12-24

Holds a live run back from being published when its provider never
answered: documents failed and no model call of the run succeeded.

    python -m eeoc_intake.evals.gate --name live-<model>

A live run's failures are part of what it measures, so a run in which
any model call succeeded is published as it is. A run in which none
did, as when the provider rejects the key or is down, measures nothing
about the extraction. The command reads the named run's newest results
in `[data] results`, prints one line that says why the run is held
back, and exits 1, so the workflow stops before the figures, the CSV
files, the index, the artifact and the commit. The line names each
error by its type and never by its message, as the spans do.
"""

########################################################################
#                                                                      #
#                               Imports                                #
#                                                                      #
########################################################################
# Standard library
from __future__ import annotations

import argparse
import glob
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

# Third-party
from kds.args import required
from kds.logs import get_logger

# Local
from eeoc_intake.config import SETTINGS, get_app_settings

########################################################################
#                                                                      #
#                           Global constants                           #
#                                                                      #
########################################################################
log = get_logger(__name__)
# log.debug("Takes the encoding the results are read in, from the config")
ENCODING: Final = SETTINGS.files_encoding
# log.debug("Takes the key only a run's results file has, from the config")
RESULTS_KEY: Final = SETTINGS.eval_results_key
# log.debug("Takes what joins the items of a list people read, from the config")
JOIN: Final = SETTINGS.labels_join

########################################################################
#                                                                      #
#                           Local constants                            #
#                                                                      #
########################################################################
# log.debug("Sets what follows a run's name in the name of each of its results files")
AFTER_NAME: Final = "-*.json"
# log.debug("Names the key that holds a run's name in its results file")
RUN_NAME: Final = "name"
# log.debug("Sets what ends an error's type and starts its message")
TYPE_END: Final = ":"


########################################################################
#                                                                      #
#                             Publish gate                             #
#                                                                      #
########################################################################
# log.debug("Defines the documents of a run that failed")
def failed(run: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Returns the results of the documents whose extraction raised.

    Args:
        run: The run's results file, as read. Required.

    Returns:
        Each failed document's result, in the run's order.
    """
    # log.debug("Takes the run, which the caller must give")
    run = required(run=run)
    # log.debug("Returns the documents that did not run to the end")
    return [case for case in run[RESULTS_KEY] if not case["ok"]]


# log.debug("Defines whether a run's provider never answered")
def unanswered(run: dict[str, Any] | None = None) -> bool:
    """Returns True when documents failed and no model call succeeded.

    A document's result counts only the model calls that succeeded, so
    a run whose documents count none got no answer from its provider.
    One call that succeeded is enough for the run to be published: its
    failures are then part of what it measures.

    Args:
        run: The run's results file, as read. Required.

    Returns:
        True when at least one document failed and no document made a
        model call that succeeded.
    """
    # log.debug("Takes the run, which the caller must give")
    run = required(run=run)
    # log.debug("Returns whether documents failed while no model call succeeded")
    return bool(failed(run)) and not any(case["calls"] for case in run[RESULTS_KEY])


# log.debug("Defines the line that says why a run is held back")
def refusal(run: dict[str, Any] | None = None) -> str:
    """Returns why the run must not be published, or an empty string.

    The line names each error by its type and never by its message,
    which can hold a request's id.

    Args:
        run: The run's results file, as read. Required.

    Returns:
        One line for a run its provider never answered; an empty string
        for a run that may be published.
    """
    # log.debug("Takes the run, which the caller must give")
    run = required(run=run)
    # log.debug("Has nothing to say about a run with an answer, or with no failure")
    if not unanswered(run):
        # log.debug("Returns the empty string")
        return ""
    # log.debug("Lists the documents that failed")
    lost = failed(run)
    # log.debug("Names each kind of error once, by its type alone")
    kinds = sorted({str(case["error"]).partition(TYPE_END)[0] for case in lost})
    # log.debug("Returns the line")
    return (
        f"{run[RUN_NAME]}: {len(lost)} of {len(run[RESULTS_KEY])} documents failed "
        f"({JOIN.join(kinds)}) and no model call succeeded; nothing is published"
    )


# log.debug("Defines how the named run's newest results are found")
def latest(results: Path | None = None, name: str | None = None) -> dict[str, Any] | None:
    """Returns the newest results of the run called `name`, or None.

    Args:
        results: The folder of run files. Required.
        name: The run's name, which starts its files' names. Required.

    Returns:
        The results of the run that started last, as read; None when
        the folder holds no results of a run with that name.
    """
    # log.debug("Takes the results folder, which the caller must give")
    results = required(results=results)
    # log.debug("Takes the name, which the caller must give")
    name = required(name=name)
    # log.debug("Reads each file named after the run, oldest first by the time in its name")
    read = [
        json.loads(path.read_text(encoding=ENCODING))
        for path in sorted(results.glob(glob.escape(name) + AFTER_NAME))
    ]
    # log.debug("Keeps that run's results, not a longer name's and not a file that holds no run")
    runs = [
        run
        for run in read
        if isinstance(run, dict) and run.get(RUN_NAME) == name and RESULTS_KEY in run
    ]
    # log.debug("Returns the newest, or None when the run has no results")
    return runs[-1] if runs else None


# log.debug("Defines the command line")
def main(argv: Sequence[str] | None = None) -> int:
    """Holds the named run back when its provider never answered.

    Args:
        argv: The command's arguments; the process's own when None.

    Returns:
        1 when the run must not be published or has no results to
        read; 0 when it may be published.
    """
    # log.debug("Describes the command")
    parser = argparse.ArgumentParser(description="Say whether a live run may be published.")
    # log.debug("Adds the run's name, which starts its files' names")
    parser.add_argument("--name", required=True, help="the run's name, such as live-<model>")
    # log.debug("Parses the command line")
    args = parser.parse_args(argv)
    # log.debug("Reads the settings")
    settings = get_app_settings()
    # log.debug("Finds the run's newest results")
    run = latest(settings.data_results, args.name)
    # log.debug("Words the line: no results to read, or why the run is held back")
    line = f"{args.name}: no results in {settings.data_results}" if run is None else refusal(run)
    # log.debug("Prints the line when there is one")
    if line:
        # log.debug("Prints it")
        print(line)
    # log.debug("Fails the command when there is a line")
    return 1 if line else 0


# log.debug("Runs the command when the module is run as a script")
if __name__ == "__main__":
    # log.debug("Exits with main's status")
    raise SystemExit(main())
