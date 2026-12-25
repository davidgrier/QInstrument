'''The rules for the layout of a control widget (see CLAUDE.md).'''
import importlib

import pytest
from qtpy import QtWidgets

from QInstrument.QInstrumentRack import QInstrumentRack

NAMES = QInstrumentRack.availableInstruments()


def panel(name, qtbot):
    module = importlib.import_module(
        QInstrumentRack._findInstrumentModule(name))
    cls = getattr(module, f'Q{name}Widget')
    widget = cls(device=cls._fakeCls()())
    qtbot.addWidget(widget)
    return widget


def margins(widget):
    m = widget.layout().contentsMargins()
    return m.left(), m.top(), m.right(), m.bottom()


@pytest.mark.parametrize('name', NAMES)
class TestLayout:

    def test_one_titled_box(self, name, qtbot):
        widget = panel(name, qtbot)
        boxes = widget.findChildren(QtWidgets.QGroupBox)
        assert len(boxes) == 1
        assert boxes[0].title()
        assert margins(widget) == (2, 1, 2, 1)
        assert margins(boxes[0]) == (10, 8, 10, 10)

    def test_no_two_labels_are_alike(self, name, qtbot):
        widget = panel(name, qtbot)
        texts = [label.text() for label in
                 widget.findChildren(QtWidgets.QLabel)
                 if label.objectName().lower().startswith('label')
                 or label.objectName().endswith('Label')]
        assert len(texts) == len(set(texts))

    def test_a_reading_is_not_a_field(self, name, qtbot):
        widget = panel(name, qtbot)
        assert not [field.objectName() for field in
                    widget.findChildren(QtWidgets.QAbstractSpinBox)
                    if field.isReadOnly()]

    def test_a_number_is_sent_when_it_is_complete(self, name, qtbot):
        widget = panel(name, qtbot)
        assert not [field.objectName() for field in
                    widget.findChildren(QtWidgets.QAbstractSpinBox)
                    if field.objectName() in widget.properties
                    and field.keyboardTracking()]


@pytest.mark.parametrize('name, inside, outside', [
    ('SR830', ['frequency', 'amplitude'], ['reference_trigger']),
    ('SR844', ['frequency'], ['reference_impedance'])])
def test_the_reference_decides_what_can_be_set(name, inside, outside, qtbot):
    widget = panel(name, qtbot)
    for internal in True, False, True:
        widget.device.set('internal_reference', internal)
        widget.device.get('internal_reference')
        for child in inside:
            assert getattr(widget, child).isEnabled() is internal
        for child in outside:
            assert getattr(widget, child).isEnabled() is not internal


def test_a_mute_generator_has_no_amplitude_to_set(qtbot):
    widget = panel('DS345', qtbot)
    for mute in True, False:
        widget.mute.setChecked(mute)
        assert widget.device.get('mute') is mute
        assert widget.amplitude.isEnabled() is not mute
        assert widget.offset.isEnabled() is not mute


def test_a_generator_has_the_range_of_its_manual(qtbot):
    widget = panel('DS345', qtbot)
    assert widget.amplitude.maximum() == 10.
    assert (widget.offset.minimum(), widget.offset.maximum()) == (-5., 5.)


def test_a_rack_scrolls_when_it_is_too_tall(qtbot):
    rack = QInstrumentRack(instruments=['DS345', 'SR830', 'SR844'], fake=True)
    qtbot.addWidget(rack)
    rack.show()
    rack.resize(rack.width(), 300)
    bar = rack._area.verticalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0)

    def nothing_is_covered():
        for slot in rack._iterSlots():
            assert (slot._closeButton.geometry().left()
                    > slot._widget.geometry().right())
            assert slot.width() <= rack._area.viewport().width()

    qtbot.waitUntil(nothing_is_covered)
    rack.close()
