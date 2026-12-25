from typing import TYPE_CHECKING
from qtpy import QtCore
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.instruments.StanfordResearch.DS345.instrument import QDS345


if TYPE_CHECKING:
    from .DS345Widget_ui import UiDS345Widget
else:
    UiDS345Widget = object


class QDS345Widget(QInstrumentWidget, UiDS345Widget):
    '''Stanford Research Systems DS345 Function Generator
    '''

    UIFILE = 'DS345Widget.ui'
    INSTRUMENT = QDS345

    def _connectSignals(self) -> None:
        super()._connectSignals()
        self.mute.toggled.connect(self._updateOutput)

    @QtCore.Slot(bool)
    def _updateOutput(self, muted: bool) -> None:
        '''Disable the amplitude and the offset while the output is mute.'''
        self.amplitude.setDisabled(muted)
        self.offset.setDisabled(muted)

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Show a value, and what can be set when the output is mute.'''
        super()._onPropertyValue(name, value)
        if name == 'mute':
            self._updateOutput(self.mute.isChecked())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.adjustSize()


if __name__ == '__main__':
    QDS345Widget.example()

__all__ = ['QDS345Widget']
