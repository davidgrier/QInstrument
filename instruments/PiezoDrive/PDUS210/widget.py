from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar
import logging
from pathlib import Path
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.PiezoDrive.PDUS210.instrument import QPDUS210
from QInstrument.widgets.QLedWidget import QLedWidget

logger = logging.getLogger(__name__)


if TYPE_CHECKING:
    from .PDUS210Widget_ui import UiPDUS210
else:
    UiPDUS210 = object


class QPDUS210Widget(QInstrumentWidget, UiPDUS210):
    '''Control widget for the PiezoDrive PDUS210 ultrasonic amplifier.

    Each quantity has a row: its setting, what is measured, whether the
    amplifier tracks it, and the gain of that tracking.  A red LED beside
    the button for the output shows whether it is on.  The instrument polls
    the measured values in its own thread, from the first time that the
    widget is shown.
    '''

    UIFILE = str(Path(__file__).parent / 'PDUS210Widget.ui')
    INSTRUMENT = QPDUS210

    wsetter: ClassVar[dict] = QInstrumentWidget.wsetter | {
        'QLedWidget': 'setValue'}
    wgetter: ClassVar[dict] = QInstrumentWidget.wgetter | {
        'QLedWidget': 'value'}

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
        self.enabled.color = QLedWidget.RED

    def _connectSignals(self) -> None:
        super()._connectSignals()
        self.enable_button.clicked.connect(self._toggleOutput)
        for tracking in (self.phaseTracking, self.powerTracking,
                         self.currentTracking):
            tracking.toggled.connect(self._updateControls)

    @QtCore.Slot()
    def _toggleOutput(self) -> None:
        '''Toggle the output: off, unless it is known to be off.'''
        self.device.set('enabled', self.device.get('enabled') is False)

    @QtCore.Slot()
    def _updateControls(self) -> None:
        '''Disable what the amplifier does not accept while it tracks.

        It sets the frequency itself while it tracks the phase, and the
        voltage while it tracks the power or the current.  The frequency
        wraps only while the phase alone is tracked.
        '''
        phase = self.phaseTracking.isChecked()
        output = (self.powerTracking.isChecked()
                  or self.currentTracking.isChecked())
        self.frequency.setEnabled(not phase)
        self.targetVoltage.setEnabled(not output)
        self.frequencyWrapping.setEnabled(phase and not output)

    def _firstShow(self) -> None:
        super()._firstShow()
        self._startPolling(self._interval)

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Show a value, and say so once when the amplifier is silent.

        The amplifier changes the frequency while it tracks the phase.  The
        setting follows it, but not while somebody is typing there.
        '''
        if name == self.device.MEASUREMENTS[0]:     # read in every poll
            self._noteAnswer(value is not None)
        if name == 'frequency' and isinstance(value, (int, float)):
            self.measuredFrequency.setValue(value)
            if self.frequency.hasFocus() and name not in self._sent:
                return
        super()._onPropertyValue(name, value)
        if name.endswith('Tracking'):
            self._updateControls()


__all__ = ['QPDUS210Widget']


if __name__ == '__main__':
    QPDUS210Widget.example()
