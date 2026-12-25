from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING
from qtpy import uic, QtCore, QtGui
from qtpy.QtWidgets import QWidget


class _SuppressArrowKeys(QtCore.QObject):
    '''Event filter that blocks Up and Down arrow key presses.

    Installed on the spinbox to prevent arrow keys from changing
    its value; the rotary encoder is the intended input device.
    '''

    def eventFilter(self,
                    obj: QtCore.QObject,
                    event: QtCore.QEvent) -> bool:
        return (event.type() == QtCore.QEvent.Type.KeyPress and
                isinstance(event, QtGui.QKeyEvent) and
                event.key() in (QtCore.Qt.Key.Key_Up,
                                QtCore.Qt.Key.Key_Down))


class QRotaryEncoderSpinBox(QWidget):
    '''QDoubleSpinBox controlled by a rotary encoder dial.

    Combines a :class:`QRotaryEncoder` dial and a
    ``QDoubleSpinBox`` into a single widget.  Turning the dial
    steps the spinbox value up or down.  The spinbox background
    color interpolates between two colors as the value moves from
    minimum to maximum.

    Parameters
    ----------
    colors : tuple[str, str] | None
        Background color interpolates from ``colors[0]`` at
        minimum to ``colors[1]`` at maximum.  Accepts any color
        string recognized by ``QColor`` (e.g. ``'white'``,
        ``'#68ff00'``).  Default: ``('white', 'red')``.

    The following ``QDoubleSpinBox`` methods are delegated
    directly:

    ``decimals``, ``setDecimals``, ``maximum``, ``minimum``,
    ``prefix``, ``setPrefix``, ``suffix``, ``setSuffix``,
    ``singleStep``, ``setSingleStep``, ``stepType``,
    ``setStepType``, ``value``, ``setValue``.
    '''

    styleSheetUpdated = QtCore.Signal(str)

    #: The value has changed.  A signal of this widget, not of the spinbox
    #: in it, so that blocking the signals of the widget blocks this one.
    valueChanged = QtCore.Signal(float)

    if TYPE_CHECKING:
        # Children of the .ui file and methods delegated to the spinbox
        # by _inheritMethods, which a type checker cannot see.
        from qtpy.QtWidgets import QDoubleSpinBox, QLabel
        from .QRotaryEncoder import QRotaryEncoder
        encoder: QRotaryEncoder
        _spinbox: QDoubleSpinBox
        label: QLabel
        decimals = QDoubleSpinBox.decimals
        setDecimals = QDoubleSpinBox.setDecimals
        maximum = QDoubleSpinBox.maximum
        minimum = QDoubleSpinBox.minimum
        prefix = QDoubleSpinBox.prefix
        setPrefix = QDoubleSpinBox.setPrefix
        suffix = QDoubleSpinBox.suffix
        setSuffix = QDoubleSpinBox.setSuffix
        singleStep = QDoubleSpinBox.singleStep
        setSingleStep = QDoubleSpinBox.setSingleStep
        stepType = QDoubleSpinBox.stepType
        setStepType = QDoubleSpinBox.setStepType
        value = QDoubleSpinBox.value
        setValue = QDoubleSpinBox.setValue

    def __init__(self,
                 *args,
                 colors: tuple[str, str] | None = None,
                 **kwargs) -> None:
        super().__init__(*args, **kwargs)
        uic.loadUi(Path(__file__).with_suffix('.ui'), self)
        # save the child spinbox before _inheritMethods overwrites it
        self._spinbox = vars(self)['value']
        self._filter = _SuppressArrowKeys(self)
        self._spinbox.installEventFilter(self._filter)
        self._inheritMethods()
        self._spinbox.valueChanged.connect(self._onValueChanged)
        self.setColors(colors or ('white', 'red'))
        self.encoder.setFocus()

    def _inheritMethods(self) -> None:
        '''Delegate QDoubleSpinBox methods to the spinbox.'''
        for method in ('decimals', 'setDecimals',
                       'maximum', 'minimum',
                       'prefix', 'setPrefix',
                       'suffix', 'setSuffix',
                       'singleStep', 'setSingleStep',
                       'stepType', 'setStepType',
                       'value', 'setValue'):
            setattr(self, method,
                    getattr(self._spinbox, method))

    def sizeHint(self) -> QtCore.QSize:
        '''Return the preferred size for the widget.

        Provides a compact default so that the widget does not expand
        aggressively in parent layouts.  The dial scales smoothly to
        whatever space it is actually allocated.
        '''
        return QtCore.QSize(80, 100)

    def title(self) -> str:
        '''Return the title label text.'''
        return self.label.text()

    def setTitle(self, text: str) -> None:
        '''Set the title label text displayed above the spinbox.

        Parameters
        ----------
        text : str
            Label text.  Pass an empty string to hide the label.
        '''
        self.label.setText(text)

    def colors(self) -> tuple[str, str] | None:
        '''Return the current color pair, or ``None``.'''
        return self._colors

    def setColors(self,
                  colors: tuple[str, str] | None) -> None:
        '''Set the spinbox background color gradient.

        Idempotent: safe to call multiple times with the same or
        different colors.

        Parameters
        ----------
        colors : tuple[str, str] | None
            ``(low_color, high_color)`` pair, or ``None`` to
            disable color interpolation.
        '''
        self._colors = colors
        if colors is not None:
            self._c1 = QtGui.QColor(colors[0])
            self._c2 = QtGui.QColor(colors[1])
            self._refreshColor()

    def setMinimum(self, value: float) -> None:
        '''Set the spinbox minimum and refresh the background.'''
        self._spinbox.setMinimum(value)
        self._refreshColor()

    def setMaximum(self, value: float) -> None:
        '''Set the spinbox maximum and refresh the background.'''
        self._spinbox.setMaximum(value)
        self._refreshColor()

    def setRange(self, minimum: float, maximum: float) -> None:
        '''Set the spinbox range and refresh the background.'''
        self._spinbox.setRange(minimum, maximum)
        self._refreshColor()

    def _refreshColor(self) -> None:
        '''Repaint the spinbox background for the current value.'''
        if self._colors is not None:
            self._setColor(self.value())

    @QtCore.Slot(float)
    def _onValueChanged(self, value: float) -> None:
        '''Show the color of *value*, and announce it.'''
        if self._colors is not None:
            self._setColor(value)
        self.valueChanged.emit(value)

    def _setColor(self, value: float) -> None:
        '''Update the spinbox background color for *value*.

        Parameters
        ----------
        value : float
            Current spinbox value, used to interpolate between
            the two endpoint colors.
        '''
        span = self.maximum() - self.minimum()
        if span == 0.:
            return
        f = (value - self.minimum()) / span
        r = (1.-f) * self._c1.redF()   + f * self._c2.redF()
        g = (1.-f) * self._c1.greenF() + f * self._c2.greenF()
        b = (1.-f) * self._c1.blueF()  + f * self._c2.blueF()
        color = QtGui.QColor.fromRgbF(r, g, b).name()
        style = (f'QDoubleSpinBox {{'
                 f' background-color: {color};'
                 f' selection-background-color: {color}; }}')
        self._spinbox.setStyleSheet(style)
        self.styleSheetUpdated.emit(style)

    @classmethod
    def example(cls) -> None:
        '''Display the widget with laser-power defaults.'''
        from qtpy.QtWidgets import QApplication
        app = (QApplication.instance() or
               QApplication(sys.argv))
        widget = cls()
        widget.setRange(0., 5.)
        widget.setSingleStep(0.01)
        widget.setValue(0.)
        widget.setSuffix(' W')
        widget.setColors(('white', '#68ff00'))
        widget.show()
        sys.exit(app.exec())


__all__ = ['QRotaryEncoderSpinBox']


if __name__ == '__main__':
    QRotaryEncoderSpinBox.example()
