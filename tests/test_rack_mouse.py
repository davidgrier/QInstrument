'''Drag handles and the dialog of the rack.'''
import pytest
from qtpy import QtCore, QtWidgets

from QInstrument import QInstrumentRack as module
from QInstrument.QInstrumentRack import QInstrumentRack

@pytest.mark.parametrize('name', QInstrumentRack.availableInstruments())
def test_every_fake_instrument_is_shown(name, qtbot, caplog):
    rack = QInstrumentRack(instruments=[name], fake=True)
    qtbot.addWidget(rack)
    rack.show()
    widget = next(rack._iterSlots())._widget
    qtbot.waitUntil(lambda: widget._thread is not None)
    qtbot.wait(20)
    if hasattr(widget.device, 'startPolling') and name not in (
            'SR830', 'SR844'):              # polled on request only
        assert widget.device._polling
    assert widget.isEnabled()
    assert 'does not answer' not in caplog.text
    rack.close()


LEFT = QtCore.Qt.MouseButton.LeftButton


@pytest.fixture
def rack(qtbot):
    rack = QInstrumentRack(instruments=['DS345', 'SR830'], fake=True)
    qtbot.addWidget(rack)
    return rack


def test_a_handle_tells_where_it_is_dragged_and_dropped(qtbot):
    handle = module._DragHandle()
    qtbot.addWidget(handle)
    handle.show()
    events = []
    handle.dragging.connect(lambda pos: events.append('dragging'))
    handle.dropped.connect(lambda pos: events.append('dropped'))
    qtbot.mousePress(handle, LEFT)
    shape = QtCore.Qt.CursorShape
    assert handle.cursor().shape() == shape.ClosedHandCursor
    qtbot.mouseRelease(handle, LEFT)
    assert handle.cursor().shape() == shape.OpenHandCursor
    assert events == ['dropped']


def test_the_picker_gives_what_was_selected(qtbot):
    picker = module._InstrumentPicker(['A', 'B'])
    qtbot.addWidget(picker)
    assert picker.selected() is None
    picker._list.setCurrentRow(1)
    assert picker.selected() == 'B'
    picker._buttons.accepted.emit()
    assert picker.result() == QtWidgets.QDialog.DialogCode.Accepted


@pytest.mark.parametrize('accepted, count', [(True, 3), (False, 2)])
def test_the_dialog_adds_an_instrument(rack, accepted, count, monkeypatch):
    code = QtWidgets.QDialog.DialogCode

    def run(picker):
        picker._list.setCurrentRow(0)
        return code.Accepted if accepted else code.Rejected

    monkeypatch.setattr(module._InstrumentPicker, 'exec', run)
    rack._addInstrumentDialog()
    names = rack.settings['instruments']
    assert len(names) == count
    if accepted:
        assert names[-1] == rack.availableInstruments()[0]


def test_an_instrument_that_cannot_be_loaded(rack, monkeypatch, caplog):
    def fail(name):
        raise ModuleNotFoundError('no such module')

    monkeypatch.setattr(module.importlib, 'import_module', fail)
    rack.addInstrumentByName('Proscan')
    assert 'Error loading' in caplog.text
    assert rack.settings['instruments'] == ['DS345', 'SR830']
