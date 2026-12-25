from typing import TYPE_CHECKING
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.Novanta.Opus.instrument import QOpus
from QInstrument.widgets.QLedWidget import QLedWidget


if TYPE_CHECKING:
    from .OpusWidget_ui import UiOpusWidget
else:
    UiOpusWidget = object


class QOpusWidget(QInstrumentWidget, UiOpusWidget):
    '''Control widget for a Laser Quantum Opus diode laser.

    Shows actual output power [W] and diode current [%] as read-only
    displays.  The requested power setpoint is controlled with a rotary
    encoder spinbox (in Watts; converted to mW for the instrument).
    Laser emission is toggled with a push-button; a red LED alongside
    the button reflects the current emission state.

    From the first time that the widget is shown, the instrument reads the
    values of the read-only displays and the emission indicator in its own
    thread, every :attr:`poll_interval` ms.
    '''

    UIFILE = 'OpusWidget.ui'
    poll_interval: int = 2000  # ms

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

    def __init__(self, *args, device=None, **kwargs) -> None:
        if device is None:
            cls = self.INSTRUMENT if self.INSTRUMENT is not None else QOpus
            device = cls().find()
        super().__init__(*args, device=device, **kwargs)
        if self.device is not None and self.device.isOpen():
            self._setupControls()

    def _setupControls(self) -> None:
        '''Configure the group title, LED color and power setpoint encoder.

        Called once after the device is confirmed open.  Updates the
        group box title with the device wavelength if available, sets the
        emission LED to red, configures the ``power_setpoint`` rotary
        encoder appearance, and applies the current ``maximum_power``
        as the encoder upper bound.
        '''
        wavelength = getattr(type(self.device), 'WAVELENGTH', None)
        if wavelength is not None:
            self.groupBox.setTitle(f'Opus {int(wavelength)} nm DPSS Laser')
        self.emission.color = QLedWidget.RED
        self.power_setpoint.setTitle('Set power [W]')
        self.power_setpoint.setSingleStep(0.01)
        self.power_setpoint.setDecimals(3)
        self.power_setpoint.setColors(('white', '#68ff00'))
        self._updatePowerRange()

    def _updatePowerRange(self) -> None:
        '''Apply power limits to the power setpoint encoder [W].

        Reads ``minimum_power`` and ``maximum_power`` from the device
        [mW] and applies them to the encoder bounds [W].  Called at
        setup and again after the first show event so that a
        ``maximum_power`` restored from the saved configuration is
        reflected in the encoder bounds.
        '''
        min_p = float(self.device.get('minimum_power') or 0.)
        max_p = float(self.device.get('maximum_power') or 1000.)
        # A limit may move the dial, which must not set the laser.
        with QtCore.QSignalBlocker(self.power_setpoint):
            self.power_setpoint.setRange(min_p / 1000., max_p / 1000.)

    def _firstShow(self) -> None:
        '''Apply the limit that was restored, and start to poll.'''
        super()._firstShow()
        self._updatePowerRange()
        self._startPolling(self.poll_interval)

    def _connectSignals(self) -> None:
        '''Connect the emission toggle button and power setpoint encoder.

        Extends the base-class connection logic to manually wire the
        ``emission_button`` toggle and the ``power_setpoint`` encoder to
        their respective slots.
        '''
        super()._connectSignals()
        self.device.polled.connect(self._onPolled)
        self.emission_button.clicked.connect(self._toggleEmission)
        self.power_setpoint.valueChanged.connect(self._setPower)

    @QtCore.Slot(float)
    def _setPower(self, value: float) -> None:
        '''Transmit a new power setpoint to the device.

        Parameters
        ----------
        value : float
            Requested power [W]; converted to mW before transmission.
        '''
        self.device.set('power', value * 1000.)

    @QtCore.Slot()
    def _toggleEmission(self) -> None:
        '''Toggle laser emission: off, unless it is known to be off.'''
        self.device.get('power')        # emission is known from the power
        self.device.set('emission', self.device.get('emission') is False)

    @QtCore.Slot(object)
    def _onPolled(self, values: dict[str, bool | float]) -> None:
        '''Show actual power, diode current, and emission state.

        Converts the instrument power [mW] to Watts for the display.  The
        power setpoint encoder is left untouched.

        Parameters
        ----------
        values : dict
            What the laser answered: empty if it did not.
        '''
        self._noteAnswer(bool(values))
        if 'power' in values:
            self.power_display.setValue(float(values['power']) / 1000.)
        if 'current' in values:
            self.current_display.setValue(float(values['current']))
        if 'emission' in values:
            self.emission.setValue(bool(values['emission']))


if __name__ == '__main__':
    QOpusWidget.example()

__all__ = ['QOpusWidget']
