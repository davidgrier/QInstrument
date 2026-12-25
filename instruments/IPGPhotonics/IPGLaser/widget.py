from typing import TYPE_CHECKING
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.IPGPhotonics.IPGLaser.instrument import QIPGLaser
from QInstrument.widgets.QLedWidget import QLedWidget


if TYPE_CHECKING:
    from .IPGLaserWidget_ui import UiIPGLaserWidget
else:
    UiIPGLaserWidget = object


class QIPGLaserWidget(QInstrumentWidget, UiIPGLaserWidget):
    '''Control widget for an IPG fiber laser.

    Displays power-supply, keyswitch, and fault status as LED indicators.
    The fault LED blinks while a fault condition is active.  Aiming beam
    and emission status are shown as red LEDs; the adjacent push-buttons
    toggle each state.  Diode current is set with a rotary encoder
    spinbox.  Output power is shown as a read-only display.

    From the first time that the widget is shown, the instrument reads its
    status in its own thread, every :attr:`poll_interval` ms.
    '''

    UIFILE = 'IPGLaserWidget.ui'
    INSTRUMENT = QIPGLaser
    poll_interval = 500  # ms

    wsetter = QInstrumentWidget.wsetter | {
        'QLedWidget':            'setValue',
        'QRotaryEncoderSpinBox': 'setValue',
    }
    wgetter = QInstrumentWidget.wgetter | {
        'QLedWidget':            'value',
        'QRotaryEncoderSpinBox': 'value',
    }
    wsignal = QInstrumentWidget.wsignal | {
        'QRotaryEncoderSpinBox': 'valueChanged',
    }

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        if self.device is not None and self.device.isOpen():
            self._setupControls()

    def _setupControls(self) -> None:
        '''Configure LED colors and rotary encoder range from device state.

        Called once after the device is confirmed open.  Sets LED colors
        (``power_supply`` and ``keyswitch`` green; ``fault`` amber;
        ``aiming`` and ``emission`` red) and initialises the ``current``
        spinbox range from ``minimum_current`` and ``maximum_current``.
        '''
        self.power_supply.color = QLedWidget.GREEN
        self.keyswitch.color    = QLedWidget.GREEN
        self.fault.color        = QLedWidget.AMBER
        self.aiming.color       = QLedWidget.RED
        self.emission.color     = QLedWidget.RED
        self.current.setSingleStep(0.5)
        self.current.setTitle('Set current [%]')
        self._updateCurrentRange()

    def _updateCurrentRange(self) -> None:
        '''Apply ``minimum_current`` and ``maximum_current`` to the spinbox.

        Called at setup and again after the first show event so that a
        ``maximum_current`` restored from the saved configuration is
        reflected in the spinbox bounds.
        '''
        min_c = float(self.device.get('minimum_current') or 0.)
        max_c = float(self.device.get('maximum_current') or 100.)
        # A limit may move the dial, which must not set the laser.
        with QtCore.QSignalBlocker(self.current):
            self.current.setRange(min_c, max_c)

    def _firstShow(self) -> None:
        '''Apply the limit that was restored, and start to poll.'''
        super()._firstShow()
        self._updateCurrentRange()
        self._startPolling(self.poll_interval)

    def _connectSignals(self) -> None:
        '''Connect widget signals to the device and wire the toggle buttons.

        Extends the base-class connection logic to manually connect the
        non-bound ``aiming_button`` and ``emission_button`` push-buttons
        to their respective toggle slots.
        '''
        super()._connectSignals()
        self.device.polled.connect(self._onPolled)
        self.aiming_button.clicked.connect(self._toggleAiming)
        self.emission_button.clicked.connect(self._toggleEmission)

    @QtCore.Slot()
    def _toggleAiming(self) -> None:
        '''Toggle the aiming beam: off, unless it is known to be off.'''
        self.device.set('aiming', self.device.get('aiming') is False)

    @QtCore.Slot()
    def _toggleEmission(self) -> None:
        '''Toggle laser emission: off, unless it is known to be off.'''
        self.device.set('emission', self.device.get('emission') is False)

    @QtCore.Slot(object)
    def _onPolled(self, status: dict[str, bool | float]) -> None:
        '''Show the status.  The ``fault`` LED blinks during a fault.

        Parameters
        ----------
        status : dict
            What :meth:`QIPGLaser.status` returned.
        '''
        self._noteAnswer(bool(status))
        for prop, value in status.items():
            widget = self.__dict__.get(prop)
            if widget is None:
                continue
            if prop == 'fault' and isinstance(widget, QLedWidget):
                if value and widget.blink:
                    continue            # do not start the blink again
                widget.blink = False
                widget.state = QLedWidget.ON if value else QLedWidget.OFF
                if value:
                    widget.blink = True
                continue
            setter = self._wmethod(widget, self.wsetter)
            if setter is None:
                continue
            widget.blockSignals(True)
            setter(value)
            widget.blockSignals(False)


if __name__ == '__main__':
    QIPGLaserWidget.example()

__all__ = ['QIPGLaserWidget']
