'''A button that is named for a method of the instrument runs it.'''
from qtpy import QtWidgets

from QInstrument.lib.QFakeInstrument import QFakeInstrument
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget

UI = '''<ui version="4.0"><class>Form</class>
<widget class="QWidget" name="Form"><layout class="QVBoxLayout" name="box">
<item><widget class="QPushButton" name="go"/></item>
</layout></widget></ui>'''


class Device(QFakeInstrument):

    def _registerMethods(self):
        self.runs = []
        self.registerMethod('go', lambda: self.runs.append('go'))


def test_a_click_runs_the_method(qtbot, tmp_path):
    path = tmp_path / 'form.ui'
    path.write_text(UI)

    class Widget(QInstrumentWidget):
        UIFILE = str(path)

    widget = Widget(device=Device())
    qtbot.addWidget(widget)
    assert isinstance(widget.go, QtWidgets.QPushButton)
    widget.go.click()
    assert widget.device.runs == ['go']


def test_everything_is_imported_with_a_star():
    names = {}
    exec('from QInstrument.instruments import *', names)
    assert {'QDS345', 'QFakeDS345', 'QDS345Widget', 'QPDUS210'} <= names.keys()
