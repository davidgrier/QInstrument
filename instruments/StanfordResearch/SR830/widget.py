from typing import TYPE_CHECKING
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.StanfordResearch.SR830.instrument import QSR830


if TYPE_CHECKING:
    from .SR830Widget_ui import UiSR830Widget
else:
    UiSR830Widget = object


class QSR830Widget(QInstrumentWidget, UiSR830Widget):
    '''Stanford Research Systems SR830 Lock-in Amplifier
    '''

    UIFILE = 'SR830Widget.ui'
    INSTRUMENT = QSR830

    def _connectSignals(self) -> None:
        super()._connectSignals()
        self.internal_reference.toggled.connect(self._updateReference)

    @QtCore.Slot(bool)
    def _updateReference(self, internal: bool) -> None:
        '''Enable what belongs to the internal or the external reference.'''
        self.frequency.setEnabled(internal)
        self.reference_trigger.setEnabled(not internal)
        self.amplitude.setEnabled(internal)

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Show a value, and what can be set when it is the reference.'''
        super()._onPropertyValue(name, value)
        if name == 'internal_reference':
            self._updateReference(self.internal_reference.isChecked())


if __name__ == '__main__':
    QSR830Widget.example()

__all__ = ['QSR830Widget']
