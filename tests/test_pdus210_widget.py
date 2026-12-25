'''The control widget of the PDUS210.'''
import pytest
from qtpy import QtWidgets

from QInstrument.instruments.PiezoDrive.PDUS210.fake import QFakePDUS210
from QInstrument.instruments.PiezoDrive.PDUS210.widget import QPDUS210Widget
from QInstrument.widgets.qreadout import QReadout


@pytest.fixture
def device(qtbot):
    return QFakePDUS210()


@pytest.fixture
def widget(device, qtbot):
    widget = QPDUS210Widget(device=device)
    qtbot.addWidget(widget)
    return widget


def test_the_button_switches_the_output(widget, device):
    for on in True, False:
        widget.enable_button.click()
        assert device.get('enabled') is on
        assert widget.enabled.value() is on


def test_the_button_switches_the_output_off_if_nothing_is_known(
        widget, device, monkeypatch):
    sent = []
    monkeypatch.setattr(device, 'get', lambda name: None)
    monkeypatch.setattr(device, 'set', lambda *args: sent.append(args))
    widget.enable_button.click()
    assert sent == [('enabled', False)]


def test_every_measurement_is_shown_as_text(widget, device):
    values = {'phase': -11, 'amplifierPower': 48210, 'current': 1184,
              'loadPower': 45900, 'impedance': 312, 'temperature': 31.4,
              'frequency': 40217.35}
    device._store.update(values)
    for name in device.MEASUREMENTS:
        device.get(name)
    shown = {readout.objectName(): readout.text()
             for readout in widget.findChildren(QReadout)}
    assert shown == {
        'phase': '-11°', 'amplifierPower': '48210 mW', 'current': '1184 mA',
        'loadPower': '45900 mW', 'impedance': '312 Ω',
        'temperature': '31.4 °C', 'measuredFrequency': '40217.35 Hz'}


def test_a_poll_does_not_replace_a_frequency_that_is_typed(
        widget, device, monkeypatch):
    monkeypatch.setattr(widget.frequency, 'hasFocus', lambda: True)
    device._store['frequency'] = 41000.
    device.get('frequency')
    assert widget.frequency.value() == 40000.
    assert widget.measuredFrequency.value() == 41000.
    monkeypatch.setattr(widget.frequency, 'hasFocus', lambda: False)
    device.get('frequency')
    assert widget.frequency.value() == 41000.


def test_a_number_is_sent_when_it_is_complete(widget, qtbot):
    boxes = widget.findChildren(QtWidgets.QAbstractSpinBox)
    assert boxes
    assert not any(box.keyboardTracking() for box in boxes)


def test_the_frequency_wraps_only_while_the_phase_is_tracked(widget, device):
    assert not widget.frequencyWrapping.isEnabled()
    device.set('phaseTracking', True)       # by a program
    assert widget.frequencyWrapping.isEnabled()
    widget.powerTracking.setChecked(True)   # by a person
    assert not widget.frequencyWrapping.isEnabled()
    widget.powerTracking.setChecked(False)
    assert widget.frequencyWrapping.isEnabled()


def test_what_the_tracking_sets_cannot_be_typed(widget):
    assert widget.frequency.isEnabled()
    assert widget.targetVoltage.isEnabled()
    widget.phaseTracking.setChecked(True)
    assert not widget.frequency.isEnabled()
    assert widget.targetVoltage.isEnabled()
    widget.powerTracking.setChecked(True)
    assert not widget.targetVoltage.isEnabled()
