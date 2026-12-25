'''pytest configuration: the tests use no display and no home of a person.

The tests build real windows.  Unless ``QT_QPA_PLATFORM`` says otherwise,
they use Qt's ``offscreen`` platform, so that a local run does not open
windows (``QT_QPA_PLATFORM=cocoa python -m pytest`` shows them).

``Configure`` keeps settings in the home directory.  The tests have a
temporary one, so that they do not replace the settings of the person who
runs them.

This runs before a test module is imported, and so before Qt is.
'''
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

_home = tempfile.mkdtemp(prefix='QInstrument-tests-')
atexit.register(shutil.rmtree, _home, ignore_errors=True)
os.environ['HOME'] = os.environ['USERPROFILE'] = _home

sys.path.insert(0, str(Path(__file__).parent.parent))   # repo root
sys.path.insert(0, str(Path(__file__).parent))           # tests/


@pytest.fixture(autouse=True)
def empty_home(tmp_path_factory, monkeypatch):
    '''Give each test a home without the settings that another one saved.

    Settings that differ from those of an instrument open a dialog, which
    waits for an answer: a test would depend on what ran before it.
    '''
    home = str(tmp_path_factory.mktemp('home'))
    monkeypatch.setenv('HOME', home)
    monkeypatch.setenv('USERPROFILE', home)
