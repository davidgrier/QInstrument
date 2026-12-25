'''Instruments in the window of another program.

Qt sends a close event to the window, and not to the widgets in it.
'''
import os
import subprocess
import sys

import pytest

pytest.importorskip('pyqtgraph')

PROGRAM = '''
import sys
from qtpy import QtCore, QtWidgets
from QInstrument.lib.QInstrumentTree import QInstrumentTree
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.lib.QSerialInstrument import QSerialInstrument


class Meter(QSerialInstrument):
    def isOpen(self): return True
    def _registerProperties(self):
        self.x = 1.
        self.registerProperty('level', getter=lambda: self.x, setter=self.put)
    def put(self, value): self.x = value


def loadUi(path, widget):
    widget.level = QtWidgets.QDoubleSpinBox(widget)
    widget.level.setObjectName('level')


import QInstrument.lib.QInstrumentWidget as module
module.uic.loadUi = loadUi


class MeterWidget(QInstrumentWidget):
    UIFILE = 'none.ui'


kind, end = sys.argv[1:]
app = QtWidgets.QApplication([])
window = QtWidgets.QWidget()
layout = QtWidgets.QVBoxLayout(window)
view = {'widget': MeterWidget, 'tree': QInstrumentTree}[kind](device=Meter())
layout.addWidget(view)
window.show()


def finish():
    assert view._thread.isRunning()
    if kind == 'widget':
        view.level.setValue(5.)
    else:
        view._device.set('level', 5.)
    if end == 'close':
        window.close()
    elif end == 'quit':
        app.quit()
    else:
        window.deleteLater()
        QtCore.QTimer.singleShot(100, app.quit)


QtCore.QTimer.singleShot(300, finish)
app.exec()
del view, window
print('ended')
'''


@pytest.mark.parametrize('end', ['close', 'quit', 'delete'])
@pytest.mark.parametrize('kind', ['widget', 'tree'])
def test_the_program_ends_well(kind, end, tmp_path):
    environment = os.environ | {'HOME': str(tmp_path),
                                'USERPROFILE': str(tmp_path)}
    program = tmp_path / 'program.py'
    program.write_text(PROGRAM)
    done = subprocess.run([sys.executable, str(program), kind, end],
                          capture_output=True, text=True, timeout=60,
                          env=environment)
    assert done.returncode == 0, done.stderr
    assert 'ended' in done.stdout
    if end != 'delete':             # nobody asked it to save
        saved = tmp_path / '.QInstrument' / 'Meter.json'
        assert '5.0' in saved.read_text()
