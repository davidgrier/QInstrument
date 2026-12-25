'''The rack program: ``python -m QInstrument``.'''
import sys

import pytest
from qtpy import QtCore, QtWidgets

from QInstrument import __main__ as program

pty = pytest.importorskip('pty')


@pytest.fixture
def handler():
    before = QtCore.qInstallMessageHandler(program._showMessage)
    yield
    QtCore.qInstallMessageHandler(before)


def test_only_the_harmless_message_is_hidden(handler, capsys):
    QtCore.qWarning(program._HARMLESS)
    QtCore.qWarning('something else')
    assert capsys.readouterr().err.strip() == 'something else'


@pytest.mark.skipif(sys.platform != 'darwin', reason='a message of macOS')
def test_opening_a_port_says_nothing(handler, capsys):
    import os

    from QInstrument.lib.QSerialInterface import QSerialInterface
    master, slave = pty.openpty()
    port = QSerialInterface()
    assert port.open(os.ttyname(slave))
    port.close()
    os.close(master)
    os.close(slave)
    assert capsys.readouterr().err == ''


def test_the_program_shows_the_instruments_that_are_named(
        monkeypatch, tmp_path, qtbot):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(sys, 'argv', ['qinstrument', '--fake', 'DS345'])
    monkeypatch.setattr(QtCore, 'qInstallMessageHandler', lambda _: None)
    racks = []

    def run(*args):
        racks.extend(w for w in QtWidgets.QApplication.topLevelWidgets()
                     if isinstance(w, program.QInstrumentRack)
                     and w.isVisible())
        return 0

    monkeypatch.setattr(QtWidgets.QApplication, 'exec', run)
    with pytest.raises(SystemExit):
        program.main()
    rack, = racks
    qtbot.addWidget(rack)
    assert rack.settings == {'instruments': ['DS345']}
