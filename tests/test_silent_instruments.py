'''An instrument that is switched off while the program runs.

Its serial port stays open, and nothing answers.
'''
import logging
import threading
import time

import pytest
from qtpy import QtCore

from QInstrument.instruments.PiezoDrive.PDUS210.instrument import QPDUS210
from QInstrument.instruments.PiezoDrive.PDUS210.widget import QPDUS210Widget
from QInstrument.instruments.PriorScientific.Proscan.instrument import QProscan
from QInstrument.instruments.StanfordResearch.DS345.instrument import QDS345
from QInstrument.instruments.StanfordResearch.SR830.instrument import QSR830
from QInstrument.instruments.StanfordResearch.SR844.instrument import QSR844


def connect(cls, answers=None, delay=0.):
    '''Return an instrument whose port gives *answers*, by command.'''
    device = cls()
    port = device._interface
    port.answers = answers or {}
    port.sent = []
    port.threads = set()

    def transmit(data):
        port.sent.append(data)
        port.threads.add(threading.get_ident())

    def receive(eol=None, raw=False):
        answer = port.answers.get(port.sent[-1], '')
        if not answer:
            time.sleep(delay)
        return answer

    def readn(n=1):
        port.threads.add(threading.get_ident())
        return port.answers.get(port.sent[-1], b'')

    port.isOpen = lambda: True
    port.transmit, port.receive, port.readn = transmit, receive, readn
    return device


@pytest.mark.parametrize('cls', [QDS345, QSR830, QSR844, QPDUS210, QProscan])
def test_no_answer_is_no_value(cls, qtbot):
    device = connect(cls)
    # kept by the program, not read
    assert device.state().keys() <= {'mute', 'flip', 'mirror'}


@pytest.mark.parametrize('cls', [QSR830, QSR844])
def test_report(cls, qtbot):
    device = connect(cls, {'SNAP?9,3,4': '1000,0.5,90'})
    assert device.report() == [1000., 0.5, 90.]
    device._interface.answers = {}
    assert device.report() is None


@pytest.mark.parametrize('answer, amplitude', [
    ('0.50VP', 0.5), ('1.25VP', 1.25), ('10.0VP', 10.), ('', None)])
def test_the_amplitude_of_a_ds345(answer, amplitude, qtbot):
    assert connect(QDS345, {'AMPL? VP': answer}).get('amplitude') == amplitude


def test_a_silent_ds345_is_not_muted(qtbot):
    device = connect(QDS345)
    device.set('mute', True)
    assert device.get('mute') is False
    assert 'AMPL 0.0VP' not in device._interface.sent


def test_a_proscan_that_answers(qtbot):
    device = connect(QProscan, {'P': '1,2,3', 'X': '4.0,4.0', '$': '1',
                                'LMT': '01'})
    assert device.position() == [1, 2, 3]
    assert device.get('stepsize') == 4.
    assert device.get('moving') is True
    assert device.active_limits() == (True, False, False, False)


def test_a_silent_proscan_reports_neither_position_nor_limits(qtbot):
    device = connect(QProscan)
    seen = []
    device.positionChanged.connect(seen.append)
    device.limitsChanged.connect(seen.append)
    device._polling = True
    device._poll()
    device.stopPolling()
    assert device.position() is None
    assert seen == []


@pytest.fixture
def thread(qtbot):
    thread = QtCore.QThread()
    yield thread
    thread.quit()
    thread.wait()


def test_the_status_of_a_pdus210_is_read_in_its_thread(thread):
    device = connect(QPDUS210, {'getSTATE': bytes(80)})
    device.moveToThread(thread)
    thread.start()
    assert device.status()['frequency'] == 0.
    assert device._interface.threads.isdisjoint({threading.get_ident()})
    device._interface.answers = {}
    assert device.status() == {}


def test_a_silent_pdus210_does_not_stop_the_window(qtbot, caplog):
    caplog.set_level(logging.INFO)
    device = connect(QPDUS210, {'readCURRENT': '7'})
    widget = QPDUS210Widget(device=device, interval=5)
    qtbot.addWidget(widget)
    widget._restoreSettings = lambda: None
    port = device._interface
    widget.show()
    qtbot.waitUntil(lambda: port.sent.count('readCURRENT') > 3)
    qtbot.waitUntil(lambda: widget.get('current') == 7)
    receive = port.receive
    port.receive = lambda *args: time.sleep(0.1) or receive(*args)
    port.answers = {}
    port.threads.clear()
    port.sent.clear()
    qtbot.waitUntil(lambda: 'does not answer' in caplog.text)
    # the interface runs between events while the instrument waits
    ticks = []
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(5)
    qtbot.wait(400)
    timer.stop()
    assert max(b - a for a, b in zip(ticks, ticks[1:], strict=False)) < 0.09
    assert threading.get_ident() not in port.threads
    assert caplog.text.count('does not answer') == 1
    assert 'Could not set' not in caplog.text
    assert widget.get('current') == 7       # the last value
    widget.close()
    assert widget._thread.isFinished()
