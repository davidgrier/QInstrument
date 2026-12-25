import pytest

from QInstrument.widgets.qreadout import QReadout


@pytest.mark.parametrize('value, decimals, suffix, text', [
    (31.42, 1, ' °C', '31.4 °C'), (-11, 0, '°', '-11°'), (3, 2, '', '3.00')])
def test_the_text(value, decimals, suffix, text, qtbot):
    readout = QReadout()
    qtbot.addWidget(readout)
    assert readout.value() is None
    assert readout.text() == QReadout.NOTHING
    readout.setProperty('decimals', decimals)
    readout.setValue(value)
    readout.setProperty('suffix', suffix)
    assert readout.text() == text
    assert readout.value() == value
    assert readout.property('decimals') == decimals
    assert readout.property('suffix') == suffix
