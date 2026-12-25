'''Check the installed wheel: ``python check_wheel.py``, outside the checkout.

A run of the tests uses the source tree, and does not notice a package or a
``.ui`` file that the wheel lacks.  CI runs this after it installs the wheel.
'''
import importlib
import os
import pkgutil

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from qtpy import QtWidgets

import QInstrument
from QInstrument.QInstrumentRack import QInstrumentRack

assert 'site-packages' in QInstrument.__file__, QInstrument.__file__
app = QtWidgets.QApplication([])
modules = [info.name for info in
           pkgutil.walk_packages(QInstrument.__path__, 'QInstrument.')]
assert not [name for name in modules if '.tests' in name], modules
for name in modules:
    if not name.endswith('__main__'):
        importlib.import_module(name)
available = QInstrumentRack.availableInstruments()
assert len(available) >= 8, available
rack = QInstrumentRack(instruments=available, fake=True)    # reads each .ui
assert rack.settings['instruments'] == available, rack.settings
print(f'{QInstrument.__file__}: {len(modules)} modules, '
      f'{len(available)} instruments')
