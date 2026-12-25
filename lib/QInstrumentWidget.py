from typing import TYPE_CHECKING, Any, ClassVar
from pathlib import Path
import inspect
import logging

from qtpy import uic, QtWidgets, QtCore
from QInstrument.lib.QSerialInstrument import QSerialInstrument
from .Configure import Configure
from .devicethread import close_view, start_thread, stop_thread
from .QReconcileDialog import QReconcileDialog
from .lazy import find_fake_cls, values_differ


logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    def _qproperty(ptype: type) -> type[property]:
        '''Type checkers see a plain property; Qt sees a Qt Property.'''
        return property
else:
    _qproperty = QtCore.Property


class QInstrumentWidget(QtWidgets.QWidget):
    '''Widget that auto-binds a Qt Designer UI to a QAbstractInstrument.

    A named widget in the UI is linked to a registered device property
    when their names match and the widget type appears in :attr:`wsetter`,
    :attr:`wgetter`, and :attr:`wsignal`.  User interaction with a linked
    widget calls :meth:`device.set`; the device value is read back and
    the widget is updated without re-triggering the signal.

    On first show, saved settings are reconciled with the hardware state
    via :class:`QReconcileDialog`, and the device is moved to a dedicated
    worker thread so that serial I/O does not block the GUI.  Settings are
    saved on close.

    Subclass this, declare :attr:`UIFILE`, and supply a device:

    .. code-block:: python

        class QDS345Widget(QInstrumentWidget):
            UIFILE = 'DS345.ui'

            def __init__(self, *args, **kwargs):
                super().__init__(*args, device=QDS345(), **kwargs)

    The ``.ui`` file is resolved relative to the subclass's source
    directory, so it works regardless of the working directory.

    Class Attributes
    ----------------
    UIFILE : str | None
        Filename of the Qt Designer ``.ui`` file.  Must be set by each
        subclass.
    INSTRUMENT : type | None
        Concrete instrument class to instantiate and search for when no
        ``device`` is supplied to ``__init__``.  When set, the base class
        calls ``INSTRUMENT().find()`` automatically so subclasses need not
        override ``__init__`` solely to locate the device.
    wsetter : dict[str, str]
        Maps widget class name to its value-setter method name.
    wgetter : dict[str, str]
        Maps widget class name to its value-getter method name.
    wsignal : dict[str, str]
        Maps widget class name to the signal emitted on user interaction.

    Signals
    -------
    propertyChanged(str, object)
        Emitted after a linked widget has updated the device, carrying
        the property name and the value that the device has.
    '''

    wsetter: ClassVar[dict] = {'QCheckBox':      'setChecked',
               'QComboBox':      'setCurrentIndex',
               'QDoubleSpinBox': 'setValue',
               'QGroupBox':      'setChecked',
               'QLabel':         'setText',
               'QLineEdit':      'setText',
               'QPushButton':    'setChecked',
               'QRadioButton':   'setChecked',
               'QReadout':       'setValue',
               'QSpinBox':       'setValue'}

    wgetter: ClassVar[dict] = {'QCheckBox':      'isChecked',
               'QComboBox':      'currentIndex',
               'QDoubleSpinBox': 'value',
               'QGroupBox':      'isChecked',
               'QLabel':         'text',
               'QLineEdit':      'text',
               'QPushButton':    'isChecked',
               'QRadioButton':   'isChecked',
               'QReadout':       'value',
               'QSpinBox':       'value'}

    wsignal: ClassVar[dict] = {'QCheckBox':      'toggled',
               'QComboBox':      'currentIndexChanged',
               'QDoubleSpinBox': 'valueChanged',
               'QGroupBox':      'toggled',
               'QLineEdit':      'editingFinished',
               'QPushButton':    'toggled',
               'QRadioButton':   'toggled',
               'QSpinBox':       'valueChanged'}

    UIFILE: str | None = None
    INSTRUMENT: type | None = None
    HARDWARE_DOMINANT: bool = False

    _answered: bool = True

    propertyChanged = QtCore.Signal(str, object)
    closeRequested = QtCore.Signal()

    def __init__(self, *args, device=None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # Duck-typed: a QAbstractInstrument, usually a QSerialInstrument
        # (isOpen) and often a QPollingMixin (stopPolling).
        self._device: Any = None
        self._configure = Configure()
        self._restored = False
        self._debounceTimers: list[QtCore.QTimer] = []
        self._sent: set[str] = set()    # changes that wait for the answer
        self._thread: QtCore.QThread | None = None
        self._closed = False
        uic.loadUi(self._uiPath(), self)
        if device is None and self.INSTRUMENT is not None:
            device = self.INSTRUMENT().find()
        self.device = device

    @_qproperty(object)
    def device(self) -> Any:
        '''QAbstractInstrument: instrument bound to this widget.

        Setting this property identifies matching properties and methods,
        syncs the UI to current device values (if open), and connects
        widget signals to the device.  Setting to ``None`` is a no-op.
        The widget is disabled if the device is not open, and when it is
        lost.
        '''
        return self._device

    @device.setter
    def device(self, device: Any) -> None:
        if device is None:
            return
        self._device = device
        self._identifyProperties()
        if self._device.isOpen():
            self._connectSignals()
            device.lost.connect(self._onLost)
            self._syncProperties()
        else:
            self.setEnabled(False)

    @QtCore.Slot()
    def _onLost(self) -> None:
        '''Disable the widget and stop its timers: the instrument is gone.'''
        self.setEnabled(False)
        for timer in self.findChildren(
                QtCore.QTimer,
                options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly):
            timer.stop()

    @_qproperty(list)
    def properties(self) -> list[str]:
        '''list[str]: device property names managed by this widget.'''
        return self._properties

    @_qproperty(list)
    def methods(self) -> list[str]:
        '''list[str]: device method names managed by this widget.'''
        return self._methods

    @_qproperty(dict)
    def settings(self) -> dict:
        '''dict: current values of all managed properties.

        Getting reads each linked widget.  Setting calls :meth:`set`
        for each key present in the supplied dict.
        '''
        return {key: self.get(key) for key in self._properties}

    @settings.setter  # pyright: ignore[reportFunctionMemberAccess]
    def settings(self, settings):
        for key, value in settings.items():
            self.set(key, value)

    def get(self, key: str):
        '''Return the current value of a named widget.

        Parameters
        ----------
        key : str
            Name of the property whose widget value to read.

        Returns
        -------
        object or None
            Current widget value, or ``None`` if *key* is not found.
        '''
        widget = self.__dict__.get(key)
        if isinstance(widget, QtWidgets.QWidget):
            getter = self._wmethod(widget, self.wgetter)
            if getter is None:
                return None
            return getter()
        logger.error(f'Unknown property {key}')
        return None

    def set(self, key: str, value=None) -> None:
        '''Set the value of a named widget.

        When *value* is provided, sets the widget directly; the widget
        then emits its signal, which propagates the change to the device.
        When *value* is ``None``, requests the current value from the
        device via :meth:`device.get`; the result arrives via
        :attr:`device.propertyValue` and is applied by
        :meth:`_onPropertyValue` with signals blocked.

        Parameters
        ----------
        key : str
            Name of the property to set.
        value : bool | int | float | str | None, optional
            Value to apply.  ``None`` (default) syncs the widget from
            the device.
        '''
        widget = self.__dict__.get(key)
        if not isinstance(widget, QtWidgets.QWidget):
            logger.error(f'Unknown property {key}')
            return
        if value is None:
            self._device.get(key)
            return
        setter = self._wmethod(widget, self.wsetter)
        if setter is None:
            logger.debug(f'No setter for widget type of {key!r}; skipping')
            return
        try:
            setter(value)
        except Exception as ex:
            logger.error(f'Could not set {key} to {value}: {ex}')

    def _wmethod(self,
                 widget: QtWidgets.QWidget,
                 method: dict) -> Any:
        '''Return the bound method named by *method* for *widget*'s type.

        Returns ``None`` if the widget's class is not in *method*, so
        callers can skip unknown widget types without raising.

        Parameters
        ----------
        widget : QWidget
            The target widget.
        method : dict
            One of :attr:`wsetter`, :attr:`wgetter`, or :attr:`wsignal`,
            mapping widget class name to method name.
        '''
        meta = widget.metaObject()
        assert meta is not None
        typeName = meta.className()
        name = method.get(typeName)
        if name is None:
            return None
        return getattr(widget, name)

    @classmethod
    def _uiPath(cls) -> Path:
        '''Return the absolute path to this class's UI file.

        Resolves :attr:`UIFILE` relative to the directory of the class
        in the MRO that defines it, so subclasses that inherit
        :attr:`UIFILE` without overriding it resolve correctly.
        '''
        for klass in cls.__mro__:
            if 'UIFILE' in klass.__dict__:
                return Path(inspect.getfile(klass)).parent / klass.UIFILE
        raise AttributeError(f'{cls.__name__} has no UIFILE defined')

    def _identifyProperties(self) -> None:
        '''Populate :attr:`_properties` and :attr:`_methods`.

        Intersects the set of UI widget names with the device's
        registered property and method names.
        '''
        uwidgets = {name for name, obj in self.__dict__.items()
                    if isinstance(obj, QtWidgets.QWidget)}
        dproperties = set(self._device.properties)
        dmethods = set(self._device.methods)
        self._properties = list(uwidgets & dproperties)
        self._methods = list(uwidgets & dmethods)

    def _syncProperties(self) -> None:
        '''Request current device values for all linked properties.

        Calls :meth:`device.get` for each property, which emits
        :attr:`propertyValue` and updates the corresponding widget
        via :meth:`_onPropertyValue`.  Works whether the device is
        on the main thread (direct connection, synchronous) or a
        worker thread (queued connection, asynchronous).
        '''
        for prop in self._properties:
            self._device.get(prop)

    def _noteAnswer(self, answered: bool) -> None:
        '''Log it when the instrument falls silent or answers again.

        For a widget that polls: one message for each change, not one for
        each poll.
        '''
        if answered == self._answered:
            return
        self._answered = answered
        name = type(self.device).__name__
        if answered:
            logger.info(f'{name} answers again')
        else:
            logger.warning(f'{name} does not answer: the values shown are '
                           'the last ones')

    @QtCore.Slot(str, object)
    def _onPropertyValue(self, name: str, value: object) -> None:
        '''Update the widget for *name* with *value*, blocking its signal.

        The widget keeps its last value if *value* is ``None``, which
        means that the instrument did not answer.

        Connected to :attr:`device.propertyValue` so that values
        arriving from either synchronous or queued :meth:`device.get`
        calls are applied without triggering a round-trip back to the
        device.

        Parameters
        ----------
        name : str
            Registered property name.
        value : object
            New value from the device.
        '''
        if value is None or name not in self._properties:
            return
        widget = self.__dict__.get(name)
        if not isinstance(widget, QtWidgets.QWidget):
            return
        setter = self._wmethod(widget, self.wsetter)
        if setter is None:
            return
        with QtCore.QSignalBlocker(widget):
            try:
                setter(value)
            except Exception as ex:
                logger.error(f'Could not set {name} to {value}: {ex}')
        if name in self._sent:
            self._sent.discard(name)
            self.waitForDevice()
            self.propertyChanged.emit(name, value)

    def _connectSignals(self) -> None:
        '''Connect linked widget signals to the device and propertyChanged.

        Connects :attr:`device.propertyValue` to :meth:`_onPropertyValue`
        so that values emitted by the device (from either direct or queued
        :meth:`device.get` calls) update the corresponding widget.

        Properties with a ``debounce`` metadata value are connected
        through a single-shot :class:`QTimer` so that rapid widget
        changes (e.g. spinbox scrolling) are coalesced: only the final
        value after the debounce interval elapses is sent to the device.
        '''
        self._device.propertyValue.connect(self._onPropertyValue)
        for prop in self._properties:
            widget = getattr(self, prop)
            signal = self._wmethod(widget, self.wsignal)
            if signal is None:
                continue
            debounce_ms = self._device.propertyMeta(prop).get('debounce', 0)
            if debounce_ms:
                self._connectDebounced(prop, signal, debounce_ms)
            else:
                signal.connect(self._setDeviceProperty)
        for method in self._methods:
            widget = getattr(self, method)
            if isinstance(widget, QtWidgets.QPushButton):
                widget.clicked.connect(
                    lambda _=False, m=method: self._device.execute(m))

    def _connectDebounced(
            self,
            prop: str,
            signal: Any,
            debounce_ms: int
    ) -> None:
        '''Connect *signal* to :meth:`_applyProperty` via a debounce timer.

        Each call creates a single-shot :class:`QTimer`.  Every signal
        emission stores the latest value and restarts the timer; the
        device is only updated when the timer fires (i.e. when the user
        pauses for *debounce_ms* milliseconds).

        Parameters
        ----------
        prop : str
            Property name passed to :meth:`_applyProperty`.
        signal : QtCore.Signal
            The widget signal to debounce.
        debounce_ms : int
            Quiet period in milliseconds before the device is updated.
        '''
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(debounce_ms)
        pending: list[Any] = [None]

        def on_change(value):
            pending[0] = value
            timer.start()

        def on_timeout():
            self._applyProperty(prop, pending[0])

        signal.connect(on_change)
        timer.timeout.connect(on_timeout)
        self._debounceTimers.append(timer)

    def _applyProperty(
            self, name: str, value: bool | int | float | str
    ) -> None:
        '''Send *value* to the device for property *name*.

        Called by both :meth:`_setDeviceProperty` (direct path) and the
        debounce timer timeout (rate-limited path).  The device answers
        with the value that it has, which :meth:`_onPropertyValue` shows.

        Parameters
        ----------
        name : str
            Registered property name.
        value : bool | int | float | str
            New value to send to the device.
        '''
        if name in self._properties:
            logger.debug(f'Setting device: {name}: {value}')
            self._sent.add(name)
            self._device.set(name, value)

    @QtCore.Slot(bool)
    @QtCore.Slot(int)
    @QtCore.Slot(float)
    @QtCore.Slot(str)
    def _setDeviceProperty(self, value: bool | int | float | str) -> None:
        '''Slot connected to non-debounced widget signals.

        Reads the sender's object name and delegates to
        :meth:`_applyProperty`.
        '''
        sender = self.sender()
        assert sender is not None
        self._applyProperty(sender.objectName(), value)

    def waitForDevice(self) -> None:
        '''Block until the device has completed the most recent change.

        Called after every device write that a linked widget asked for,
        before :attr:`propertyChanged` is emitted.
        The base implementation is a no-op; subclasses should override
        this if the instrument requires a settling delay.
        '''

    def showEvent(self, event) -> None:
        '''Reconcile device settings on first show.

        On the first time the widget is shown, schedules
        :meth:`_firstShow` via a zero-delay timer so that reconciliation
        runs after Qt has finished processing the show event.  This
        avoids a crash caused by opening a modal dialog (nested event
        loop) from inside an event handler.  Subsequent show events are
        passed through without reconciling.
        '''
        device_open = self._device is not None and self._device.isOpen()
        if not self._restored and device_open:
            self._restored = True
            QtCore.QTimer.singleShot(0, self._firstShow)
            app = QtCore.QCoreApplication.instance()
            assert app is not None
            app.aboutToQuit.connect(self._onQuit)
        self._closed = False
        super().showEvent(event)

    @QtCore.Slot()
    def _firstShow(self) -> None:
        '''Run first-show reconciliation after the event loop is idle.

        Restores saved settings and syncs the UI while the device is still
        on the main thread, then moves the device to a dedicated worker
        thread.  Polling is not started automatically; call
        :meth:`startPolling` explicitly or connect a control to it when
        continuous updates are needed.
        '''
        self._restoreSettings()
        self._syncProperties()
        self._startDeviceThread()

    def _startPolling(self, interval: int | None = None) -> None:
        '''Start the poll loop of the device, in the thread of the device.

        For a subclass that extends :meth:`_firstShow`.  The device
        inherits :class:`~QInstrument.lib.QPollingMixin.QPollingMixin`.
        ``QMetaObject.invokeMethod`` would not find ``startPolling`` in a
        fake, whose first base class does not have it.

        Parameters
        ----------
        interval : int or None, optional
            Milliseconds between polls.  Default: the ``POLL_INTERVAL``
            of the device.
        '''
        if interval:
            self._device.POLL_INTERVAL = interval
        self._device.later(self._device.startPolling)

    def _startDeviceThread(self) -> None:
        '''Move the device into a dedicated worker thread.

        Only applies to :class:`QSerialInstrument` instances — fake
        instruments stay on the main thread.  After this call,
        :meth:`device.set` and :meth:`device.execute` are queued for the
        worker thread, so that the GUI does not wait for the instrument;
        :meth:`device.get` waits for its answer.
        '''
        if not isinstance(self._device, QSerialInstrument):
            return
        self._thread = start_thread(self, self._device)

    def _restoreSettings(self) -> None:
        '''Reconcile hardware state with the saved configuration file.

        Reads the current hardware state via :attr:`device.settings`
        and the saved configuration via :meth:`Configure.read`.

        - **No saved file**: writes hardware values to the config file
          and returns without changing the hardware.
        - **Files match**: no action.
        - **Files differ**: shows a :class:`QReconcileDialog`.  If the
          user chooses "Keep Hardware" (or dismisses the dialog), the
          config file is updated to reflect the hardware.  If the user
          chooses "Use Saved", the saved values are pushed to the device.

        The default button in the dialog is controlled by
        :attr:`HARDWARE_DOMINANT`.
        '''
        hw = self._device.settings
        saved = self._configure.read(self._device)

        if saved is None:
            self._configure.save(self._device)
            return

        diff_keys = [
            k for k in hw
            if k in saved and values_differ(hw[k], saved[k])
        ]

        if not diff_keys:
            return

        dialog = QReconcileDialog(
            hw, saved, diff_keys,
            hardware_dominant=self.HARDWARE_DOMINANT,
            parent=self,
        )
        accepted = dialog.exec()

        if not accepted or dialog.keep_hardware:
            self._configure.save(self._device)
        else:
            self._device.settings = saved

    @QtCore.Slot()
    def _onQuit(self) -> None:
        '''Close this part of a window, which nobody else has told.'''
        if not self._closed:
            close_view(self)

    def closeEvent(self, event) -> None:
        '''Stop the worker thread and save settings when the widget is closed.

        Stops the device worker thread before saving so that no queued
        slot calls arrive after the widget is gone.  If the device has a
        :meth:`stopPolling` slot, it is called before the thread is
        stopped; it only sets a flag, so it is safe from any thread.
        Saves using the current widget values (which reflect the last
        known device state) rather than querying the device directly,
        avoiding any cross-thread read.  Only saves if the widget was
        previously shown, so that test widgets closed during teardown do
        not overwrite saved configuration.  Pending debounced changes are
        dropped: they would otherwise reach a device whose widget is gone.
        '''
        for timer in self._debounceTimers:
            timer.stop()                # a pending change dies with the widget
        if self._thread is not None:
            stop_thread(self._thread, self._device)
        if self._restored and self._device is not None:
            self._configure.save(self._device, settings=self.settings)
        self._closed = True
        super().closeEvent(event)

    @classmethod
    def example(cls) -> None:
        '''Display the widget.

        Creates a ``QApplication``, instantiates the widget, shows it,
        and runs the event loop.

        Intended to be called from ``__main__`` in each widget module:

        .. code-block:: python

            if __name__ == '__main__':
                QMyWidget.example()
        '''
        import sys
        from qtpy.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)
        widget = cls()
        if widget._device is None or not widget._device.isOpen():
            fake_cls = cls._fakeCls()
            if fake_cls is None:
                print(f'{cls.__name__}: instrument not found '
                      'or not connected.')
                return
            print(f'{cls.__name__}: instrument not found, '
                  f'using {fake_cls.__name__}.')
            widget = cls(device=fake_cls())
        widget.adjustSize()
        widget.show()
        sys.exit(app.exec())

    @classmethod
    def _fakeCls(cls) -> type | None:
        '''Return the fake instrument class from the sibling ``fake`` module.

        Delegates to :func:`~QInstrument.lib.lazy.find_fake_cls`.
        '''
        return find_fake_cls(cls)

__all__ = ['QInstrumentWidget']
