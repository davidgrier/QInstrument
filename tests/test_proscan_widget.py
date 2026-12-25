'''The control widget of the stage.'''
import pytest

from QInstrument.instruments.PriorScientific.Proscan.fake import QFakeProscan
from QInstrument.instruments.PriorScientific.Proscan.widget import (
    QProscanWidget)


class Stage(QFakeProscan):

    def __init__(self):
        self.calls = []
        super().__init__()

    def stepLeft(self):
        self.calls.append('left')

    def stepRight(self):
        self.calls.append('right')

    def stepForward(self):
        self.calls.append('up')

    def stepBackward(self):
        self.calls.append('down')

    def set_velocity(self, velocity):
        self.calls.append(velocity)


@pytest.fixture
def widget(qtbot):
    widget = QProscanWidget(device=Stage(), interval=5)
    qtbot.addWidget(widget)
    widget._restoreSettings = lambda: None
    yield widget
    widget.close()


def shown(widget):
    return [widget._readout('x').value(), widget._readout('y').value(),
            widget.z.value()]


def test_the_position_is_polled(widget, qtbot):
    widget.show()
    qtbot.waitUntil(lambda: getattr(widget.device, '_polling', False))
    widget.device.set_position([1, 2, 3])
    qtbot.waitUntil(lambda: shown(widget) == [1, 2, 3])


@pytest.mark.parametrize('position', [None, [1, 2]])
def test_what_is_no_position_is_not_shown(widget, position):
    widget._onPositionChanged([4, 5, 6])
    widget._onPositionChanged(position)
    assert shown(widget) == [4, 5, 6]


def test_the_limits_are_marked_and_logged_once(widget, caplog):
    normal = widget._readout('x').styleSheet(), widget.z.styleSheet()
    widget._onLimitsChanged((True, False, False, False))
    widget._onLimitsChanged((True, False, False, False))
    assert widget._readout('x').styleSheet() != widget._readout('y').styleSheet()
    assert caplog.text.count('Limit switch active') == 1
    widget._onLimitsChanged(None)
    assert widget._readout('x').styleSheet() == widget._readout('y').styleSheet()
    assert widget.z.styleSheet() == normal[1]


def test_the_joystick_moves_the_stage(widget):
    for direction in 'left', 'right', 'up', 'down':
        widget.joystick.stepped.emit(direction)
    assert widget.device.calls == ['left', 'right', 'up', 'down']
    widget._updateVelocity([1, 2])
    assert widget.device.calls[-1] == [1, 2]


def test_the_advanced_settings_are_hidden_first(widget):
    assert widget.advanced.isHidden()
    widget.advancedToggle.setChecked(True)
    assert not widget.advanced.isHidden()
    assert widget.advancedToggle.text().startswith('▾')
    widget.advancedToggle.setChecked(False)
    assert widget.advanced.isHidden()
