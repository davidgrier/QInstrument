'''The serial port of an instrument goes away while it is in use.'''
import os

import pytest
from qtpy import QT5, QtCore, QtWidgets
from QInstrument.lib.QInstrumentTree import QInstrumentTree
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.lib.QPollingMixin import QPollingMixin
from QInstrument.lib.QSerialInstrument import QSerialInstrument

pty = pytest.importorskip('pty')
tty = pytest.importorskip('tty')


class Meter(QPollingMixin, QSerialInstrument):

    comm = dict(eol='\n', timeout=20)
    POLL_INTERVAL = 10
    unplug = None       # the fixture supplies it

    def _registerProperties(self):
        self.registerProperty('x', getter=lambda: self.getValue('X?'),
                              setter=lambda v: self.transmit(f'X{v}'))


class MeterWidget(QInstrumentWidget):

    UIFILE = 'X.ui'


@pytest.fixture(autouse=True)
def ui(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))

    def loadUi(path, widget):
        widget.x = QtWidgets.QDoubleSpinBox(widget)
        widget.x.setObjectName('x')

    monkeypatch.setattr('QInstrument.lib.QInstrumentWidget.uic.loadUi',
                        loadUi)


@pytest.fixture
def meter(qtbot):
    '''Return an open instrument that ``unplug()`` disconnects.'''
    master, port = pty.openpty()
    tty.setraw(port)
    meter = Meter()
    assert meter.open(os.ttyname(port))
    os.close(port)
    ends = [master]

    def unplug():
        os.close(ends.pop())

    meter.unplug = unplug
    yield meter
    if ends:
        unplug()


def errors(caplog):
    return [r for r in caplog.records if r.levelname == 'ERROR']


@pytest.mark.parametrize('use', [
    pytest.param(lambda meter: None, marks=pytest.mark.skipif(
        QT5, reason='Qt 5 notices at the next command')),
    lambda meter: meter.get('x'),
    lambda meter: meter.set('x', 1.),
    lambda meter: meter.startPolling()],
    ids=['idle', 'get', 'set', 'polling'])
def test_a_lost_instrument_is_closed_and_says_so_once(
        meter, qtbot, caplog, use):
    reasons = []
    meter.lost.connect(reasons.append)
    meter.unplug()
    use(meter)
    qtbot.waitUntil(lambda: bool(reasons))
    qtbot.wait(50)
    assert len(reasons) == 1
    assert len(errors(caplog)) == 1
    assert not meter.isOpen()
    assert meter.get('x') is None
    assert meter.state() == {}


def test_closing_an_instrument_is_not_losing_it(meter, qtbot, caplog):
    with qtbot.assertNotEmitted(meter.lost, wait=50):
        meter.close()
        meter.unplug()
    assert not errors(caplog)


@pytest.mark.parametrize('kind', [MeterWidget, QInstrumentTree])
def test_the_interface_is_disabled(meter, qtbot, kind):
    if kind is QInstrumentTree:
        pytest.importorskip('pyqtgraph')
    interface = kind(device=meter)
    qtbot.addWidget(interface)
    timer = QtCore.QTimer(interface)
    timer.start(1000)
    interface._startDeviceThread()      # as when it is shown
    assert interface.isEnabled()
    with qtbot.waitSignal(meter.lost):
        meter.unplug()
        meter.set('x', 1.)
    qtbot.waitUntil(lambda: not interface.isEnabled())
    if kind is MeterWidget:
        assert not timer.isActive()
    interface.close()
