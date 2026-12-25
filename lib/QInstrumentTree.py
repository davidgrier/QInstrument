import logging
from typing import Any
from qtpy import QtCore
from QInstrument.lib.QAbstractInstrument import QAbstractInstrument
from QInstrument.lib.Configure import Configure
from QInstrument.lib.QReconcileDialog import QReconcileDialog
from QInstrument.lib.QSerialInstrument import QSerialInstrument
from QInstrument.lib.devicethread import (
    close_view, start_thread, stop_thread)
from QInstrument.lib.lazy import find_fake_cls, values_differ

try:
    from pyqtgraph.parametertree import Parameter, ParameterTree
except ImportError as exc:
    raise ImportError(
        "pyqtgraph is required for QInstrumentTree. "
        "Install it with: pip install 'QInstrument[tree]'"
    ) from exc

logger = logging.getLogger(__name__)

_PTYPE_MAP: dict[type, str] = {
    float: 'float',
    int:   'int',
    bool:  'bool',
    str:   'str',
}


class QInstrumentTree(ParameterTree):
    '''ParameterTree that auto-builds from a QAbstractInstrument.

    An alternative to :class:`QInstrumentWidget` that uses a pyqtgraph
    ``ParameterTree`` instead of a Qt Designer ``.ui`` file.  The tree is
    constructed at runtime from the device's property registry so no UI
    file is needed.  Property metadata (``ptype``, ``minimum``, ``maximum``,
    ``step``) registered via :meth:`registerProperty` maps directly to
    pyqtgraph parameter types and constraints.  Read-only properties
    (``setter=None``) appear as non-editable display items.  Registered
    methods appear as action buttons.

    On first show, saved settings are reconciled with the hardware state
    via :class:`QReconcileDialog`, and the device is moved to a dedicated
    worker thread so that serial I/O does not block the GUI.  Settings are
    saved on close.

    Subclass this for each instrument and declare :attr:`INSTRUMENT`:

    .. code-block:: python

        class QDS345Tree(QInstrumentTree):
            INSTRUMENT = QDS345

    To restrict the tree to a subset of properties and methods, declare
    :attr:`FIELDS` on the subclass or pass ``fields`` to ``__init__``:

    .. code-block:: python

        class QDS345Tree(QInstrumentTree):
            INSTRUMENT = QDS345
            FIELDS = ['frequency', 'amplitude', 'function']

        # or at instantiation time:
        tree = QDS345Tree(fields=['frequency', 'amplitude'])

    The order of names in :attr:`FIELDS` controls display order.  If any
    name does not match a registered property or method a warning is
    issued and all properties and methods are shown instead.

    When ``device`` is not supplied to ``__init__``, the base class
    calls ``INSTRUMENT().find()`` automatically.  Pass an explicit
    ``device`` to override (e.g. to inject a fake for testing).

    Class Attributes
    ----------------
    INSTRUMENT : type | None
        The concrete instrument class to instantiate and search for when
        no ``device`` is supplied.  Must be a :class:`QSerialInstrument`
        subclass (or any class whose no-arg constructor returns an object
        with a ``find()`` method).  ``None`` means no auto-instantiation.
    FIELDS : list[str] | None
        Names of properties and/or methods to display, in display order.
        ``None`` (the default) shows all registered properties and methods.

    Parameters
    ----------
    device : QAbstractInstrument, optional
        Instrument to display.  When omitted and :attr:`INSTRUMENT` is
        set, the instrument is located via ``INSTRUMENT().find()``.
    fields : list[str] | None, optional
        Overrides :attr:`FIELDS` for this instance.  ``None`` defers to
        the class attribute.
    '''

    INSTRUMENT: type | None = None
    FIELDS: list[str] | None = None
    HARDWARE_DOMINANT: bool = False

    def __init__(self, *args,
                 device: QAbstractInstrument | None = None,
                 fields: list[str] | None = None,
                 **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._device: Any = None
        self._params: dict[str, Parameter] = {}
        self._updating: bool = False
        self._restored: bool = False
        self._thread: QtCore.QThread | None = None
        self._closed = False
        self._configure = Configure()
        self._fields: list[str] | None = (
            fields if fields is not None else self.FIELDS)
        self._visibleProps: list[str] = []
        self._visibleMethods: list[str] = []
        if device is None and self.INSTRUMENT is not None:
            device = self.INSTRUMENT().find()
        self.device = device

    @property
    def device(self) -> QAbstractInstrument | None:
        '''QAbstractInstrument: instrument bound to this tree.

        Setting this property builds the parameter tree from the
        device's registered properties and methods, syncs current
        values if the device is open, and connects signals.  Setting
        to ``None`` is a no-op.  The tree is disabled if the device
        is not open, and when it is lost.
        '''
        return self._device

    @device.setter
    def device(self, device: QAbstractInstrument | None) -> None:
        if device is None:
            return
        self._device = device
        self._buildTree()
        if device.isOpen():  # pyright: ignore[reportAttributeAccessIssue]
            self._connectSignals()
            device.lost.connect(self._onLost)
            self._syncProperties()
        else:
            self.setEnabled(False)

    @QtCore.Slot()
    def _onLost(self) -> None:
        '''Disable the tree: the instrument is gone.'''
        self.setEnabled(False)

    def _resolveFields(self) -> None:
        '''Resolve :attr:`_fields` against the device registry.

        Populates :attr:`_visibleProps` and :attr:`_visibleMethods` with
        the ordered lists of property and method names to display.

        If :attr:`_fields` is ``None``, all registered properties and
        methods are used.  Otherwise each name is validated against the
        device registry.  If any name is unrecognised a warning is issued
        and the full set is used as a fallback so the instrument remains
        usable.
        '''
        all_props = self._device.properties
        all_methods = self._device.methods

        if self._fields is None:
            self._visibleProps = list(all_props)
            self._visibleMethods = list(all_methods)
            return

        known = {*all_props, *all_methods}
        unknown = [n for n in self._fields if n not in known]
        if unknown:
            logger.warning(
                '%s: unrecognised field(s) %r in FIELDS/fields; '
                'displaying all properties and methods. '
                'Known names: %r',
                type(self._device).__name__,
                unknown,
                sorted(known),
            )
            self._visibleProps = list(all_props)
            self._visibleMethods = list(all_methods)
            return

        prop_set = set(all_props)
        meth_set = set(all_methods)
        self._visibleProps = [n for n in self._fields if n in prop_set]
        self._visibleMethods = [n for n in self._fields if n in meth_set]

    def _buildTree(self) -> None:
        '''Build the parameter tree from the device's registered
        properties and methods.

        Calls :meth:`_resolveFields` to determine which properties and
        methods to display, then creates typed parameters for each.
        Metadata ``minimum``/``maximum`` are mapped to parameter limits;
        ``step`` is forwarded directly, ``unit`` is shown after the value,
        and a property that has ``choices`` is a drop-down.  Read-only
        properties are rendered non-editable.  Methods become ``action``
        parameters (buttons).
        The root group is labelled with the instrument class name.
        '''
        self._resolveFields()
        self._params = {}
        children = []

        for name in self._visibleProps:
            meta = self._device.propertyMeta(name)
            ptype = meta.get('ptype', float)
            pg_type = _PTYPE_MAP.get(ptype, 'str')
            readonly = meta.get('readonly', False)
            value = ptype() if ptype in _PTYPE_MAP else ''

            kw: dict = dict(name=name, type=pg_type, value=value,
                            readonly=readonly)
            if 'choices' in meta:
                kw.update(type='list', limits=meta['choices'])
                del kw['value']         # the first choice
                children.append(kw)
                continue
            if pg_type == 'float':
                kw['decimals'] = 10     # 1000 Hz, not 1e+03 Hz
            if 'unit' in meta:
                kw['suffix'] = meta['unit']
            if not readonly and pg_type in ('float', 'int'):
                if 'minimum' in meta and 'maximum' in meta:
                    kw['limits'] = (meta['minimum'], meta['maximum'])
                if 'step' in meta:
                    kw['step'] = meta['step']
            children.append(kw)

        children.extend(dict(name=name, type='action')
                        for name in self._visibleMethods)

        root = Parameter.create(
            name=type(self._device).__name__,
            type='group',
            children=children,
        )
        self._params = {
            name: root.child(name)
            for name in self._visibleProps + self._visibleMethods
        }
        self.setParameters(root, showTop=True)

    def _syncProperties(self) -> None:
        '''Request current device values for all visible properties.

        Calls :meth:`device.get` for each property, which emits
        :attr:`device.propertyValue` and updates the tree via
        :meth:`_onDevicePropertyValue`.
        '''
        for name in self._visibleProps:
            self._device.get(name)

    def _connectSignals(self) -> None:
        '''Connect parameter signals to the device and device signals to
        the tree.

        Each writable property's ``sigValueChanged`` is wired to
        :meth:`_onParamChanged`.  Each method's ``sigActivated`` calls
        :meth:`device.execute`.  The device's ``propertyValue`` signal
        is wired to :meth:`_onDevicePropertyValue` so that external
        device changes (e.g. polling) are reflected in the tree.
        '''
        for name in self._visibleProps:
            meta = self._device.propertyMeta(name)
            if not meta.get('readonly', False):
                self._params[name].sigValueChanged.connect(
                    lambda p, v, n=name: self._onParamChanged(n, v))

        for name in self._visibleMethods:
            self._params[name].sigActivated.connect(  # pyright: ignore[reportAttributeAccessIssue]
                lambda p, n=name: self._device.execute(n))

        self._device.propertyValue.connect(self._onDevicePropertyValue)

    def showEvent(self, event) -> None:
        '''Reconcile device settings and move to a worker thread on first show.

        Schedules :meth:`_firstShow` via a zero-delay timer so that
        reconciliation runs after Qt finishes processing the show event,
        avoiding a nested event loop inside an event handler.  Subsequent
        show events are passed through unchanged.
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
        '''Restore settings, sync the tree, then start the device thread.

        Restores saved settings and syncs the tree while the device is
        still on the main thread, then moves the device to a dedicated
        worker thread.  Polling is not started automatically; call
        :meth:`startPolling` explicitly or connect a control to it when
        continuous updates are needed.
        '''
        self._restoreSettings()
        self._syncProperties()
        self._startDeviceThread()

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

    @QtCore.Slot()
    def _onQuit(self) -> None:
        '''Close this part of a window, which nobody else has told.'''
        if not self._closed:
            close_view(self)

    def closeEvent(self, event) -> None:
        '''Stop the worker thread and save settings when the tree is closed.

        Stops the device worker thread before saving so that no queued
        slot calls arrive after the tree is gone.  If the device has a
        :meth:`stopPolling` slot, it is called before the thread is
        stopped; it only sets a flag, so it is safe from any thread.
        Only saves if the tree was previously shown, so that test
        instances closed during teardown do not overwrite saved
        configuration.
        '''
        if self._thread is not None:
            stop_thread(self._thread, self._device)
        if self._restored and self._device is not None:
            self._configure.save(self._device)
        self._closed = True
        super().closeEvent(event)

    def _onParamChanged(self, name: str, value) -> None:
        '''Send a tree-initiated value change to the device.

        The device answers with the value that it has, which
        :meth:`_onDevicePropertyValue` shows.  Guarded by
        :attr:`_updating`, so that the answer is not sent back.

        Parameters
        ----------
        name : str
            Registered property name.
        value :
            New value from the parameter widget.
        '''
        if self._updating:
            return
        self._device.set(name, value)

    @QtCore.Slot(str, object)
    def _onDevicePropertyValue(self, name: str, value) -> None:
        '''Update the tree when the device reports a new property value.

        Connected to :attr:`device.propertyValue`.  Guarded by
        :attr:`_updating` to avoid feedback loops with
        :meth:`_onParamChanged`.

        Parameters
        ----------
        name : str
            Property name emitted by the device.
        value :
            New value from the device.
        '''
        if self._updating or name not in self._params:
            return
        if value is None and self._params[name].type() != 'str':
            return              # no answer: keep the last value
        self._updating = True
        try:
            self._allowChoice(name, value)
            self._params[name].setValue(value)
        except Exception:
            logger.debug(f'Could not update tree for {name!r} = {value!r}')
        finally:
            self._updating = False

    def _allowChoice(self, name: str, value) -> None:
        '''Add *value* to the choices of *name* if it is not one of them.

        The drop-down would show its first choice instead.
        '''
        param = self._params[name]
        if param.type() != 'list':
            return
        choices = param.opts['limits']
        if not isinstance(choices, dict):
            choices = {str(choice): choice for choice in choices}
        if value not in choices.values():
            logger.warning(f'{name} is {value!r}, which is not one of '
                           f'its choices')
            param.setLimits(choices | {str(value): value})

    @classmethod
    def example(cls) -> None:
        '''Display the tree.

        Creates a ``QApplication``, instantiates the tree, shows it,
        and runs the event loop.  Falls back to the fake device class
        from the sibling ``fake`` module if no instrument is connected.

        Intended to be called from ``__main__`` in each tree module:

        .. code-block:: python

            if __name__ == '__main__':
                QMyTree.example()
        '''
        import sys
        from qtpy.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)
        tree = cls()
        if tree.device is None or not tree.device.isOpen():  # pyright: ignore[reportAttributeAccessIssue]
            fake_cls = cls._fakeCls()
            if fake_cls is None:
                print(f'{cls.__name__}: instrument not found'
                      ' or not connected.')
                return
            print(f'{cls.__name__}: instrument not found, '
                  f'using {fake_cls.__name__}.')
            tree = cls(device=fake_cls())
        tree.show()
        sys.exit(app.exec())

    @classmethod
    def _fakeCls(cls) -> type | None:
        '''Return the fake instrument class from the sibling ``fake`` module.

        Delegates to :func:`~QInstrument.lib.lazy.find_fake_cls`.
        '''
        return find_fake_cls(cls)


__all__ = ['QInstrumentTree']
