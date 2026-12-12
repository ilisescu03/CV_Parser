"""Phase 0 smoke test: the package imports and the CLI entry point runs."""

import cv_parser
from cv_parser.cli import main


def test_version():
    assert cv_parser.__version__


def test_cli_runs():
    assert main([]) == 0
