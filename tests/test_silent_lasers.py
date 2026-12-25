'''A laser that is switched off, or unplugged, while the program runs.

The serial port stays open, because it belongs to the adapter in the
computer: the laser does not answer.
'''
import logging
import threading

import pytest
from instruments.IPGPhotonics.IPGLaser.instrument import QIPGLaser
from instruments.IPGPhotonics.IPGLaser.widget import QIPGLaserWidget
from instruments.Novanta.Opus._widget import QOpusWidget
from instruments.Novanta.Opus.instrument import QOpus
from instruments.Novanta.Opus1064.instrument import QOpus1064


class Wire:
    '''Stands in for the serial port.'''

    ANSWERS: dict = {}

    def __init__(self):
        self.answers = dict(self.ANSWERS)
        self.sent = []
        super().__init__()

    def isOpen(self):
        return True

    def close(self):
        pass

    def handshake(self, data, **kwargs):
        self.sent.append(data)
        return self.answers.get(data, '')


class IPG(Wire, QIPGLaser):

    ANSWERS = {'STA': f'STA: {0x200000}', 'ROP': 'ROP: Off',
               'RCS': 'RCS: 20.0', 'RCT': 'RCT: 25.0', 'RFV': 'RFV: 1.2.3'}
    ON, OFF, EMITTING = 'EMON', 'EMOFF', {'STA': 'STA: 4'}


class Opus(Wire, QOpus):

    ANSWERS = {'POWER?': '0000.0mW', 'CURRENT?': '050.0%',
               'LASTEMP?': '25.0C', 'PSUTEMP?': '30.0C',
               'STATUS?': 'ENABLED', 'VERSION?': 'MPC-D'}
    ON, OFF, EMITTING = 'ON', 'OFF', {'POWER?': '0100.0mW'}


@pytest.fixture(params=[(IPG, QIPGLaserWidget), (Opus, QOpusWidget)],
                ids=['IPG', 'Opus'])
def widget(request, qtbot):
    device, widget = request.param
    widget = widget(device=device())
    qtbot.addWidget(widget)
    poll(widget)
    return widget


def poll(widget):
    '''Poll once.'''
    widget.device._polling = True
    widget.device._poll()
    widget.device.stopPolling()


@pytest.fixture
def laser(widget):
    return widget.device


def test_everything_is_read_from_a_laser_that_answers(laser):
    assert laser.state().keys() == laser.properties.keys()


@pytest.mark.parametrize('answer', ['', 'x#7'])
def test_no_answer_is_no_value(laser, answer):
    known = {'maximum_current', 'minimum_current', 'maximum_power',
             'minimum_power', 'wavelength'}
    laser.answers = dict.fromkeys(laser.answers, answer)
    laser.get('power')
    unknown = laser.state().keys() - known
    assert unknown <= {'firmware', 'version', 'status'}
    if not answer:
        assert not unknown


def test_the_widget_says_once_that_the_laser_is_silent(widget, laser, caplog):
    caplog.set_level(logging.INFO)
    answers, laser.answers = laser.answers, {}
    poll(widget)
    poll(widget)
    assert caplog.text.count('does not answer') == 1
    laser.answers = answers
    poll(widget)
    poll(widget)
    assert caplog.text.count('answers again') == 1


def test_the_button_toggles_the_emission(widget, laser):
    widget._toggleEmission()
    assert laser.ON in laser.sent
    laser.sent.clear()
    laser.answers |= laser.EMITTING
    widget._toggleEmission()
    assert laser.OFF in laser.sent
    assert laser.ON not in laser.sent


def test_the_button_switches_a_silent_laser_off(widget, laser):
    laser.answers = {}
    laser.sent.clear()
    widget._toggleEmission()
    assert laser.OFF in laser.sent
    assert laser.ON not in laser.sent


def test_a_silent_laser_does_not_claim_to_have_no_fault(qtbot):
    laser = IPG()
    laser.answers = {}
    assert laser.fault_detail() == ['no answer']


def test_a_silent_laser_does_not_stop_the_window(
        widget, laser, qtbot, caplog):
    caplog.set_level(logging.INFO)
    widget._restoreSettings = lambda: None
    widget.poll_interval = 5
    threads, waiting = set(), set()

    def handshake(data, **kwargs):
        threads.add(threading.get_ident())
        return ''

    def ask(function, *args):
        waiting.add(threading.get_ident())
        return QIPGLaser._ask(laser, function, *args)

    widget.show()
    qtbot.waitUntil(lambda: widget._thread is not None)
    laser.flush()
    laser.handshake, laser._ask = handshake, ask
    qtbot.waitUntil(lambda: 'does not answer' in caplog.text)
    qtbot.wait(50)
    assert threads
    assert threading.get_ident() not in threads | waiting
    assert caplog.text.count('does not answer') == 1
    widget.close()
    assert widget._thread.isFinished()


@pytest.mark.parametrize('cls, view, limit, dial, shown', [
    (IPG, QIPGLaserWidget, {'maximum_current': 40.}, 'current', 40.),
    (Opus, QOpusWidget, {'maximum_power': 400.}, 'power_setpoint', 0.4)])
def test_the_dial_has_the_limit_that_was_saved(
        cls, view, limit, dial, shown, qtbot, monkeypatch):
    widget = view(device=cls())
    qtbot.addWidget(widget)
    monkeypatch.setattr(widget, '_restoreSettings',
                        lambda: setattr(widget.device, 'settings', limit))
    widget.show()
    qtbot.waitUntil(lambda: widget._thread is not None)
    qtbot.waitUntil(
        lambda: getattr(widget, dial).maximum() == pytest.approx(shown))
    widget.close()


def test_the_fault_lamp_of_an_ipg_laser_blinks(qtbot):
    widget = QIPGLaserWidget(device=IPG())
    qtbot.addWidget(widget)
    widget.device.answers['STA'] = 'STA: 2'
    poll(widget)
    assert widget.fault.blink
    widget.fault.state = widget.fault.OFF       # the dark half of a blink
    poll(widget)
    assert widget.fault.state == widget.fault.OFF
    widget.device.answers['STA'] = 'STA: 0'
    poll(widget)
    assert not widget.fault.blink
    assert widget.fault.state == widget.fault.OFF


def test_the_displays_of_an_opus_show_what_the_laser_gives(qtbot):
    widget = QOpusWidget(device=Opus())
    qtbot.addWidget(widget)
    widget.device.answers |= Opus.EMITTING
    poll(widget)
    assert widget.power_display.value() == pytest.approx(0.1)
    assert widget.current_display.value() == pytest.approx(50.)
    assert widget.emission.value()


class Opus1064(Wire, QOpus1064):
    '''Cannot be set to less than 2 W, where the dial begins.'''

    ANSWERS = Opus.ANSWERS | {'POWER?': '3000.0mW'}


@pytest.mark.parametrize('cls, view', [
    (IPG, QIPGLaserWidget), (Opus, QOpusWidget), (Opus1064, QOpusWidget)])
def test_opening_the_widget_sets_nothing(cls, view, qtbot):
    laser = cls()
    widget = view(device=laser)
    qtbot.addWidget(widget)
    widget._restoreSettings = lambda: None
    for timer in widget._debounceTimers:
        timer.setInterval(1)
    widget.show()
    qtbot.wait(100)
    widget.close()
    assert set(laser.sent) <= laser.ANSWERS.keys()


@pytest.mark.parametrize('cls, view, dial, value, command', [
    (IPG, QIPGLaserWidget, 'current', 30., 'SDC 30.0'),
    (Opus1064, QOpusWidget, 'power_setpoint', 2.5, 'POWER=2500.0')])
def test_the_dial_sets_the_laser(cls, view, dial, value, command, qtbot):
    laser = cls()
    widget = view(device=laser)
    qtbot.addWidget(widget)
    for timer in widget._debounceTimers:
        timer.setInterval(1)
    getattr(widget, dial).setValue(value)
    qtbot.wait(50)
    assert laser.sent.count(command) == 1
