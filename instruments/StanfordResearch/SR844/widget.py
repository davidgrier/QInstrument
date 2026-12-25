from typing import TYPE_CHECKING
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.StanfordResearch.SR844.instrument import QSR844


if TYPE_CHECKING:
    from .SR844Widget_ui import UiSR844Widget
else:
    UiSR844Widget = object


class QSR844Widget(QInstrumentWidget, UiSR844Widget):
    '''Stanford Research Systems SR844 RF Lock-in Amplifier
    '''

    UIFILE = 'SR844Widget.ui'
    INSTRUMENT = QSR844

    def _connectSignals(self) -> None:
        super()._connectSignals()
        self.internal_reference.toggled.connect(self._updateReference)

    @QtCore.Slot(bool)
    def _updateReference(self, internal: bool) -> None:
        '''Enable what belongs to the internal or the external reference.'''
        self.frequency.setEnabled(internal)
        self.reference_impedance.setEnabled(not internal)

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Show a value, and what can be set when it is the reference.'''
        super()._onPropertyValue(name, value)
        if name == 'internal_reference':
            self._updateReference(self.internal_reference.isChecked())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.adjustSize()


if __name__ == '__main__':
    QSR844Widget.example()

__all__ = ['QSR844Widget']
