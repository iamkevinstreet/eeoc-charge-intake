########################################################################
#                                                                      #
#                      backend/tests/test_gate.py                      #
#                                                                      #
########################################################################
"""
Author:            Kevin Street
Created on:        2026-12-24
Last modified on:  2026-12-24

Tests the publish gate: a live run is held back when documents failed
and no model call succeeded, one call that succeeded lets it through,
the line names an error's type and never its message, and the command
reads the newest results of the run it is given.
"""

########################################################################
#                                                                      #
#                               Imports                                #
#                                                                      #
########################################################################
# Standard library
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Final

# Third-party
import pytest
from kds.args import required
from kds.logs import get_logger

# Local
from eeoc_intake.config import get_app_settings
from eeoc_intake.evals.gate import latest, main, refusal, unanswered
from support import RUN

########################################################################
#                                                                      #
#                           Global constants                           #
#                                                                      #
########################################################################
log = get_logger(__name__)

########################################################################
#                                                                      #
#                           Local constants                            #
#                                                                      #
########################################################################
# log.debug("Sets the error of a document whose model call met a rejected key")
REJECTED: Final = (
    "AuthenticationError: Error code: 401 - {'type': 'error', 'error': {'type': "
    "'authentication_error', 'message': 'invalid x-api-key'}, 'request_id': 'req_made_up'}"
)
# log.debug("Sets the name of the run the tests write")
NAME: Final = "live-made-up-model"
# log.debug("Sets when the earlier of two runs started, and the time in its file's name")
EARLIER: Final = ("2026-10-17T01:51:21+00:00", "20261017T015121Z")
# log.debug("Sets when the later of two runs started, and the time in its file's name")
LATER: Final = ("2026-12-23T01:31:14+00:00", "20261223T013114Z")


########################################################################
#                                                                      #
#                              Gate tests                              #
#                                                                      #
########################################################################
# log.debug("Defines a live run of documents the provider failed, then answered ones")
def _run(
    *, failed: int = 0, answered: int = 0, name: str = NAME, started: str = LATER[0]
) -> dict[str, Any]:
    """Returns a run as its results file holds it.

    Args:
        failed: How many documents failed with no model call.
        answered: How many documents made one call that succeeded.
        name: The run's name.
        started: When the run started, as an ISO time.

    Returns:
        The run, its failed documents first.
    """
    # log.debug("Copies the shared run")
    run = copy.deepcopy(RUN)
    # log.debug("Takes its first document, which was answered, as the pattern")
    pattern = run["results"][0]
    # log.debug("Makes the failed documents, then the answered ones")
    run["results"] = [
        {**pattern, "ok": False, "scores": {}, "error": REJECTED, "cost_usd": 0.0, "calls": 0}
        for _ in range(failed)
    ] + [copy.deepcopy(pattern) for _ in range(answered)]
    # log.debug("Returns the run under its name, with its start and counts")
    return run | {
        "name": name,
        "started_at": started,
        "cases": failed + answered,
        "failures": failed,
    }


# log.debug("Defines how a run is written where the live results are")
def _write(
    folder: Path | None = None, stamp: str | None = None, run: dict[str, Any] | None = None
) -> None:
    """Writes the run as <name>-<stamp>.json, making the folder.

    Args:
        folder: The folder of live results. Required.
        stamp: The time in the file's name. Required.
        run: The run to write. Required.
    """
    # log.debug("Takes the folder, which the caller must give")
    folder = required(folder=folder)
    # log.debug("Takes the time, which the caller must give")
    stamp = required(stamp=stamp)
    # log.debug("Takes the run, which the caller must give")
    run = required(run=run)
    # log.debug("Makes the folder if it is not there yet")
    folder.mkdir(parents=True, exist_ok=True)
    # log.debug("Writes the run under its name and time")
    (folder / f"{run['name']}-{stamp}.json").write_text(json.dumps(run), encoding="utf-8")


# log.debug("Defines the test: a run the provider never answered is held back")
def test_a_run_the_provider_never_answered_is_held_back() -> None:
    """Checks the line counts the failures and names their type."""
    # log.debug("Builds a run of three documents, each refused for its key")
    run = _run(failed=3)
    # log.debug("Checks the run counts as unanswered")
    assert unanswered(run)
    # log.debug("Checks the line: the run, the count, the type, and what follows")
    assert refusal(run) == (
        f"{NAME}: 3 of 3 documents failed (AuthenticationError) "
        "and no model call succeeded; nothing is published"
    )
    # log.debug("Checks nothing of the provider's message is in the line")
    assert "req_made_up" not in refusal(run) and "x-api-key" not in refusal(run)


# log.debug("Defines the test: one call that succeeded lets the run through")
def test_one_call_that_succeeded_lets_the_run_through() -> None:
    """Checks a run's failures are published with what it measured."""
    # log.debug("Builds a run of two failed documents and one answered")
    run = _run(failed=2, answered=1)
    # log.debug("Checks the run is not held back and has no line")
    assert not unanswered(run) and refusal(run) == ""


# log.debug("Defines the test: the measure is model calls, not documents that passed")
def test_the_measure_is_model_calls_not_documents_that_passed() -> None:
    """Checks a pass with no model call does not let a run through.

    A run with no failure is never held back, whatever its calls.
    """
    # log.debug("Builds a run of one failed document and one answered")
    run = _run(failed=1, answered=1)
    # log.debug("Takes the answered document's model call away, leaving it passed")
    run["results"][1]["calls"] = 0
    # log.debug("Checks the run is held back: a document failed and no call succeeded")
    assert unanswered(run)
    # log.debug("Takes the failed document out, leaving a run with no failure and no call")
    run["results"] = run["results"][1:]
    # log.debug("Checks the run is not held back, and neither is a run of no documents")
    assert not unanswered(run) and not unanswered(_run())


# log.debug("Defines the test: the newest results of the named run are the ones read")
def test_the_newest_results_of_the_named_run_are_read(tmp_path: Path) -> None:
    """Checks a longer name's run and a file with no run are left out.

    Args:
        tmp_path: A temporary folder pytest makes for this test.
    """
    # log.debug("Writes an earlier run that was answered")
    _write(tmp_path, EARLIER[1], _run(answered=2, started=EARLIER[0]))
    # log.debug("Writes a later run of the same name that was not")
    _write(tmp_path, LATER[1], _run(failed=2))
    # log.debug("Writes a run whose longer name starts the same way, with a still later time")
    _write(tmp_path, "20261224T000000Z", _run(answered=2, name=f"{NAME}-2"))
    # log.debug("Writes a file named after the run that holds no run")
    (tmp_path / f"{NAME}-figures.json").write_text(json.dumps({"data": []}), encoding="utf-8")
    # log.debug("Reads the newest results of the run")
    run = latest(tmp_path, NAME)
    # log.debug("Checks they are the later run's")
    assert run is not None and (run["started_at"], run["failures"]) == (LATER[0], 2)
    # log.debug("Checks a run with no results has none to read")
    assert latest(tmp_path, "live-another-model") is None


# log.debug("Defines the test: the command fails for a run that must not be published")
def test_the_command_fails_for_a_run_that_must_not_be_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Checks main() returns 1 with one line, and 0 with none.

    Args:
        tmp_path: A temporary folder pytest makes for this test.
        monkeypatch: pytest's helper for patching the environment and
            objects.
        capsys: pytest's capture of what the test prints.
    """
    # log.debug("Points [data] results at a folder of this test's own")
    monkeypatch.setenv("DATA_RESULTS", str(tmp_path / "results"))
    # log.debug("Forgets any cached settings, so the command reads these")
    get_app_settings.cache_clear()
    # log.debug("Checks the command fails while the run has no results")
    assert main(["--name", NAME]) == 1
    # log.debug("Checks it says so")
    assert capsys.readouterr().out.startswith(f"{NAME}: no results in ")
    # log.debug("Writes a run the provider never answered")
    _write(tmp_path / "results", EARLIER[1], _run(failed=2, started=EARLIER[0]))
    # log.debug("Checks the command fails")
    assert main(["--name", NAME]) == 1
    # log.debug("Checks it prints the one line")
    assert capsys.readouterr().out == refusal(_run(failed=2)) + "\n"
    # log.debug("Writes a later run of the same name that was answered")
    _write(tmp_path / "results", LATER[1], _run(failed=1, answered=1))
    # log.debug("Checks the command succeeds")
    assert main(["--name", NAME]) == 0
    # log.debug("Checks it prints nothing")
    assert capsys.readouterr().out == ""
