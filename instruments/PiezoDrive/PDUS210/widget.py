from __future__ import annotations

from typing import TYPE_CHECKING
import logging
from pathlib import Path
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.PiezoDrive.PDUS210.instrument import QPDUS210

logger = logging.getLogger(__name__)


if TYPE_CHECKING:
    from .PDUS210Widget_ui import UiPDUS210
else:
    UiPDUS210 = object


class QPDUS210Widget(QInstrumentWidget, UiPDUS210):
    '''Control widget for the PiezoDrive PDUS210 ultrasonic amplifier.

    Displays measured values (current, voltage, frequency, impedance, phase,
    load power, amplifier power, temperature) and provides controls for
    setpoints and tracking modes.  The instrument polls the measured values
    in its own thread, from the first time that the widget is shown.
    '''

    UIFILE = str(Path(__file__).parent / 'PDUS210Widget.ui')
    INSTRUMENT = QPDUS210

    def __init__(self, *args, interval: int | None = None, **kwargs) -> None:
        '''Initialize the widget.

        Parameters
        ----------
        interval : int or None, optional
            Milliseconds between polls.
            Default: :attr:`QPDUS210.POLL_INTERVAL`.
        '''
        super().__init__(*args, **kwargs)
        self._interval = interval

    def _firstShow(self) -> None:
        super()._firstShow()
        if self._interval:
            self.device.POLL_INTERVAL = self._interval
        QtCore.QMetaObject.invokeMethod(
            self.device, 'startPolling',
            QtCore.Qt.ConnectionType.QueuedConnection)

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Show a value, and say so once when the amplifier is silent.'''
        if name == self.device.MEASUREMENTS[0]:     # read in every poll
            self._noteAnswer(value is not None)
        super()._onPropertyValue(name, value)


__all__ = ['QPDUS210Widget']


if __name__ == '__main__':
    QPDUS210Widget.example()
