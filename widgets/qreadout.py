from qtpy import QtCore, QtWidgets


class QReadout(QtWidgets.QLabel):
    '''A measured value with its unit, as plain text.

    For what an instrument reports and nobody can edit.  A read-only
    spinbox looks like a setting.  The text can be selected and copied.

    Qt Designer shows ``decimals`` and ``suffix`` as properties.

    Properties
    ==========
    decimals : int
        Digits after the decimal point.  Default: 0.
    suffix : str
        Text after the number, such as ``' Hz'``.  Default: empty.
    '''

    #: Shown until there is a value.
    NOTHING: str = '–'

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._value: float | None = None
        self._decimals = 0
        self._suffix = ''
        align = QtCore.Qt.AlignmentFlag
        self.setAlignment(align.AlignRight | align.AlignVCenter)
        self.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self._show()

    def value(self) -> float | None:
        '''Return the value, or ``None`` if there has been none.'''
        return self._value

    def setValue(self, value: float) -> None:
        '''Show *value*.

        Parameters
        ----------
        value : float
            Number in the unit of the suffix.
        '''
        self._value = value
        self._show()

    def _show(self) -> None:
        text = (self.NOTHING if self._value is None
                else f'{self._value:.{self._decimals}f}{self._suffix}')
        self.setText(text)

    def _getDecimals(self) -> int:
        return self._decimals

    def setDecimals(self, decimals: int) -> None:
        '''Set the number of digits after the decimal point.

        Parameters
        ----------
        decimals : int
            Number of digits.
        '''
        self._decimals = decimals
        self._show()

    def _getSuffix(self) -> str:
        return self._suffix

    def setSuffix(self, suffix: str) -> None:
        '''Set the text after the number.

        Parameters
        ----------
        suffix : str
            Unit, with a space before it if it needs one.
        '''
        self._suffix = suffix
        self._show()

    decimals = QtCore.Property(int, _getDecimals, setDecimals)
    suffix = QtCore.Property(str, _getSuffix, setSuffix)


__all__ = ['QReadout']
