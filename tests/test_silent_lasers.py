'''A laser that is switched off, or unplugged, while the program runs.

The serial port stays open, because it belongs to the adapter in the
computer: the laser does not answer.
'''
import logging

import pytest
from instruments.IPGPhotonics.IPGLaser.instrument import QIPGLaser
from instruments.IPGPhotonics.IPGLaser.widget import QIPGLaserWidget
from instruments.Novanta.Opus._widget import QOpusWidget
from instruments.Novanta.Opus.instrument import QOpus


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
    widget._timer.stop()
    widget._poll()
    return widget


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
    widget._poll()
    widget._poll()
    assert caplog.text.count('does not answer') == 1
    laser.answers = answers
    widget._poll()
    widget._poll()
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
