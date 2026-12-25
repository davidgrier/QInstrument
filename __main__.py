'''Entry point for the QInstrument rack application.

Run as:
    python -m QInstrument [INSTRUMENT ...]
    qinstrument [INSTRUMENT ...]

If no instrument names are given, the previously saved rack
configuration is restored from
``~/.QInstrument/QInstrumentRack.json``.

Pass ``-f`` / ``--fake`` to load fake instruments instead of probing
for real hardware; all widgets will be fully enabled.
'''
import sys
import argparse

from qtpy import QtCore
from qtpy.QtWidgets import QApplication
from QInstrument.QInstrumentRack import QInstrumentRack


#: Qt says this on macOS (sic) whenever a serial port is opened in a program
#: that has windows.  The port works: Qt cannot watch it for exceptions in
#: the main thread, and a port that goes away is noticed when it is used.
_HARMLESS = 'QSocketNotifier::Exception is not supported on iOS'


def _showMessage(mode, context, message: str | None) -> None:
    '''Write a message of Qt to ``stderr``, as Qt does, but not that one.'''
    if message != _HARMLESS:
        print(QtCore.qFormatLogMessage(mode, context, message),
              file=sys.stderr, flush=True)


def main() -> None:
    '''Launch the QInstrument rack application.'''
    if sys.platform == 'darwin':
        QtCore.qInstallMessageHandler(_showMessage)
    parser = argparse.ArgumentParser(
        prog='qinstrument',
        description='QInstrument rack controller',
    )
    parser.add_argument(
        'instruments', nargs='*',
        metavar='INSTRUMENT',
        help='instrument names to load (e.g. DS345 SR830)',
    )
    parser.add_argument(
        '-f', '--fake', action='store_true',
        help='use fake instruments instead of probing for hardware',
    )
    args = parser.parse_args()
    app = QApplication.instance() or QApplication(sys.argv)
    rack = QInstrumentRack(
        instruments=args.instruments or None,
        fake=args.fake,
    )
    rack.setWindowTitle('QInstrument')
    rack.setMinimumWidth(400)
    rack.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
