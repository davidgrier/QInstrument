'''A saved setting never switches an output on.'''
import json

import pytest

from QInstrument.instruments.IPGPhotonics.IPGLaser import QFakeIPGLaser, QIPGLaserWidget
from QInstrument.instruments.IPGPhotonics.IPGLaser.tree import QIPGLaserTree
from QInstrument.instruments.Novanta.Opus532 import QFakeOpus532, QOpus532Widget
from QInstrument.instruments.Novanta.Opus532.tree import QOpus532Tree
from QInstrument.instruments.PiezoDrive.PDUS210 import QFakePDUS210, QPDUS210Widget
from QInstrument.instruments.PiezoDrive.PDUS210.tree import QPDUS210Tree
from QInstrument.lib.QReconcileDialog import QReconcileDialog

OUTPUTS = [
    (QFakeIPGLaser, QIPGLaserWidget, 'emission', 'maximum_current', 50.),
    (QFakeIPGLaser, QIPGLaserTree, 'emission', 'maximum_current', 50.),
    (QFakeOpus532, QOpus532Widget, 'emission', 'maximum_power', 50.),
    (QFakeOpus532, QOpus532Tree, 'emission', 'maximum_power', 50.),
    (QFakePDUS210, QPDUS210Widget, 'enabled', 'targetVoltage', 5),
    (QFakePDUS210, QPDUS210Tree, 'enabled', 'targetVoltage', 5),
]


@pytest.mark.parametrize('fake, view, output, other, value', OUTPUTS)
def test_use_saved_leaves_the_output_off(
        fake, view, output, other, value, qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    asked = []

    def useSaved(dialog):
        asked.append(dialog)
        dialog._use_saved()
        return True

    monkeypatch.setattr(QReconcileDialog, 'exec', useSaved)
    device = fake()
    calls = []
    device.properties[output].setter = calls.append
    widget = view(device=device)
    qtbot.addWidget(widget)
    # a file of a version that saved the output
    with open(widget._configure.configname(device), 'w') as file:
        json.dump({output: True, other: value}, file)
    widget._restoreSettings()
    assert asked
    assert device.get(other) == value       # the rest is restored
    assert calls == []


@pytest.mark.parametrize('fake, output',
                         {(row[0], row[2]) for row in OUTPUTS})
def test_the_output_is_no_setting_but_can_be_set(fake, output):
    device = fake()
    assert output not in device.settings
    assert output in device.properties
    calls = []
    device.properties[output].setter = calls.append
    device.settings = {output: True}
    assert calls == []
    device.set(output, True)
    assert calls == [True]
