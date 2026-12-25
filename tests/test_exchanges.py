'''A command that takes several exchanges is not interrupted by a poll.'''
import threading

import numpy as np
import pytest
from qtpy import QtCore

from QInstrument.instruments.Novanta.Opus.instrument import QOpus
from QInstrument.instruments.PriorScientific.Proscan.instrument import QProscan
from QInstrument.instruments.StanfordResearch.DS345.instrument import QDS345
from QInstrument.instruments.Tektronix.TDS1000.instrument import QTDS1000


def connect(cls, replies):
    '''Return an instrument whose port gives *replies* to each command.'''
    device = cls()
    port = device._interface
    port.sent = []
    port.waiting = []

    def transmit(data):
        port.sent.append(data)
        port.waiting[:] = replies.get(data, [])

    def receive(eol=None, raw=False):
        return port.waiting.pop(0) if port.waiting else ''

    def readn(n=1):
        data, port.waiting[0] = port.waiting[0][:n], port.waiting[0][n:]
        return data

    port.isOpen = lambda: True
    port.transmit, port.receive, port.readn = transmit, receive, readn
    return device


@pytest.fixture
def worker(qtbot):
    thread = QtCore.QThread()
    thread.start()
    yield thread
    thread.quit()
    thread.wait()


LINES = ['STAGE = H101', 'TYPE = 1', 'END']
HOURS = ['Laser: 12 Hours', 'PSU: 13 Hours']
SCOPE = {'WFMPRE:YOFF?': ['0'], 'WFMPRE:XINCR?': ['1'], 'HOR:POS?': ['0'],
         'WFMPRE:YMULT?': ['1'], 'WFMPRE:YZERO?': ['0'],
         'CURVE?': [b'#12\x01\x02\n']}


@pytest.mark.parametrize('cls, replies, call, result', [
    (QProscan, {'STAGE': LINES}, lambda d: d.stage(), LINES),
    (QProscan, {'FOCUS': LINES}, lambda d: d.focus(), LINES),
    (QProscan, {'?': LINES}, lambda d: d.description(), LINES),
    (QOpus, {'TIMERS?': HOURS}, lambda d: d.timers(), HOURS),
    (QDS345, {'LDWF?0,2': ['1']}, lambda d: d.load_waveform([1, 2]), None),
    (QDS345, {'AMOD?2': ['1']},
     lambda d: d.amplitude_modulation([0, 1]), None),
    (QTDS1000, SCOPE, lambda d: list(d.data()[1]), [1, 2]),
])
def test_one_job_for_the_thread_of_the_instrument(
        cls, replies, call, result, worker):
    device = connect(cls, replies)
    device.moveToThread(worker)
    jobs = []

    def ask(function, *args):
        if threading.current_thread() is threading.main_thread():
            jobs.append(function)
        return cls._ask(device, function, *args)

    device._ask = ask
    assert call(device) == result
    assert len(jobs) == 1


def words(data):
    return np.frombuffer(data, dtype='<i2')


def test_a_waveform_is_sent_low_byte_first(qtbot):
    device = connect(QDS345, {'LDWF?0,4': ['1']})
    device.load_waveform([1, 2.4, -3000, 3000])
    assert list(words(device._interface.sent[-1])) == [
        1, 2, -2047, 2047, 3]


def test_a_modulation_is_sent_low_byte_first(qtbot):
    device = connect(QDS345, {'AMOD?3': ['1']})
    device.amplitude_modulation([0, 0.5, 2.])       # 2 is limited to 1
    *_, data, enable = device._interface.sent
    assert enable == 'MENA1'
    points = [0, 16384, 32767]
    assert list(words(data)[:3]) == points
    assert words(data)[3] == np.int64(sum(points)).astype('<i2')


@pytest.mark.parametrize('load', ['load_waveform', 'amplitude_modulation'])
def test_no_data_is_sent_to_a_ds345_that_is_not_ready(load, qtbot, caplog):
    device = connect(QDS345, {})
    getattr(device, load)([0, 1])
    assert not any(isinstance(sent, bytes) for sent in device._interface.sent)
    assert 'MENA1' not in device._interface.sent
    assert 'ot able to load' in caplog.text


@pytest.mark.parametrize('load, points', [
    ('load_waveform', 16301), ('amplitude_modulation', 10001)])
def test_too_many_points(load, points, qtbot, caplog):
    device = connect(QDS345, {})
    getattr(device, load)(np.zeros(points))
    assert device._interface.sent == []
    assert 'at most' in caplog.text
