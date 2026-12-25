import logging
from concurrent.futures import Future, wait
from dataclasses import dataclass, field
from functools import partial
from qtpy import QtCore
from typing import Any, Callable, Iterable


logger = logging.getLogger(__name__)

# sentinel: auto-generate getter/setter from the _name convention
_AUTO: Any = object()


@dataclass
class PropertySpec:
    '''What an instrument says about one of its properties.

    Made by :meth:`QAbstractInstrument.registerProperty` and kept in
    :attr:`QAbstractInstrument.properties`.  The attributes have the names
    that they have in the ``PropertySpec`` of QVideo, so that one program
    can describe instruments and cameras.

    Read and write a property with :meth:`QAbstractInstrument.get` and
    :meth:`QAbstractInstrument.set`, which use the thread of the
    instrument, and not with :attr:`getter` and :attr:`setter`.

    Attributes
    ----------
    getter : callable
        Reads the value.
    setter : callable or None
        Applies a value; ``None`` for a property that is read-only.
    ptype : type
        The Python type of the value.
    minimum, maximum, step : float or None
        Describe a number.
    unit : str or None
        The unit of the value, as it is shown (``'Hz'``).
    choices : list, dict or None
        The valid values, if there are only a few: a list, or a dict that
        gives the value for each label (``{'10 ms': 6}``) if the instrument
        uses codes.  See :func:`codes`.
    debounce : int or None
        Milliseconds that a widget waits after the last change.
    readback : bool
        ``False`` if the getter does not tell what the setter has set.
    extra : dict
        Any other metadata, by name.
    '''

    getter: Callable[[], Any]
    setter: Callable[[Any], Any] | None
    ptype: type = float
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None
    unit: str | None = None
    choices: list | dict[str, Any] | None = None
    debounce: int | None = None
    readback: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def meta(self) -> dict[str, Any]:
        '''The metadata that were given, by name.'''
        given = {key: getattr(self, key) for key in _META
                 if getattr(self, key) is not None}
        if not self.readback:
            given['readback'] = False
        return given | self.extra


_META = ('minimum', 'maximum', 'step', 'unit', 'choices', 'debounce')


def codes(*labels: str) -> dict[str, int]:
    '''Return :attr:`PropertySpec.choices` for codes that count from 0.

    ``codes('High', 'Normal')`` is ``{'High': 0, 'Normal': 1}``.
    '''
    return {label: code for code, label in enumerate(labels)}


class _InstrumentMeta(type(QtCore.QObject)):
    '''Marks an instrument whose constructors, all of them, have finished.'''

    def __call__(cls, *args, **kwargs):
        instrument = super().__call__(*args, **kwargs)
        instrument.__dict__['_isComplete'] = True
        return instrument


class QAbstractInstrument(QtCore.QObject, metaclass=_InstrumentMeta):
    '''Abstract base class for scientific instruments.

    Models instrument state as named properties registered via
    :meth:`registerProperty` and accessed through the thread-safe
    :meth:`get` and :meth:`set` slots.  Methods are registered via
    :meth:`registerMethod` and invoked by name via :meth:`execute`.

    A property is also an attribute: ``lockin.frequency`` is
    ``lockin.get('frequency')``, and ``lockin.frequency = 1000.`` is
    ``lockin.set('frequency', 1000.)``.  A misspelled name raises
    ``AttributeError``: once an instrument has been constructed, no public
    attribute can be added to it.  An instrument that needs more is a
    subclass.  An attribute that the class defines comes before a property
    with the same name.

    This class has no concept of hardware communication.  A concrete
    transport subclass (e.g. :class:`QSerialInstrument`) provides the
    I/O layer and higher-level communication helpers.

    An instrument that has been moved to a worker thread is used in that
    thread only.  :meth:`set` and :meth:`execute` may be called from any
    thread: the call is queued, in order, and returns at once.
    :meth:`get` and :attr:`settings` wait for the calls before them and
    for the answer.  Other methods run in the thread that calls them,
    but each exchange with a serial instrument runs in its own thread
    (see :class:`QSerialInstrument`), so that replies are not mixed up.

    Signals
    -------
    propertyValue(str, object)
        Emitted by :meth:`get` and :meth:`set` with the property name
        and the value that the instrument has.  A value that is out of
        date, because another :meth:`set` of the property is waiting,
        is not announced.
    '''

    PropertyValue = bool | int | float | str
    Settings = dict[str, PropertyValue]

    #: Properties that are left out of :attr:`settings`, and so are never
    #: restored from a file: those that would make the instrument act when
    #: nobody asked it to, such as the emission of a laser.  Use :meth:`set`.
    _VOLATILE: frozenset[str] = frozenset()

    propertyValue = QtCore.Signal(str, object)
    #: Emitted once, with the reason, when the instrument has gone (its
    #: cable was pulled).  The instrument is closed by then.
    lost = QtCore.Signal(str)
    _call = QtCore.Signal(object)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.mutex = QtCore.QMutex()
        self._properties: dict[str, PropertySpec] = {}
        self._methods = {}
        self._waiting: dict[str, int] = {}  # calls of set() in the queue
        self._call.connect(self._run)
        self._registerProperties()
        self._registerMethods()

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}()'

    def __getattr__(self, name: str) -> Any:
        '''Read a property; called if there is no such attribute.'''
        if name in self.__dict__.get('_properties', ()):
            return self.get(name)
        raise self._noAttribute(name)

    def __setattr__(self, name: str, value: Any) -> None:
        '''Set a property, or an attribute that exists or is private.'''
        if not self._isNew(name):
            super().__setattr__(name, value)
        elif name in self._properties:
            self.set(name, value)
        else:
            raise self._noAttribute(name)

    def __dir__(self) -> list[str]:
        '''List the properties too, for tab completion.'''
        return [*super().__dir__(), *self.__dict__.get('_properties', ())]

    def _isNew(self, name: str) -> bool:
        '''Return whether assigning *name* would add a public attribute.'''
        return ('_isComplete' in self.__dict__
                and not name.startswith('_')
                and name not in self.__dict__
                and not hasattr(type(self), name))

    def _noAttribute(self, name: str) -> AttributeError:
        '''Return the error for *name*; Python adds a similar name.'''
        return AttributeError(
            f"'{type(self).__name__}' object has no attribute '{name}'",
            name=name, obj=self)

    def _isElsewhere(self) -> bool:
        '''Return True if the caller must hand its request over.

        That is so if the instrument lives in a worker thread that is
        running, and the caller is in another one.  An instrument in the
        main thread is used directly, because a script may have no event
        loop there to answer.
        '''
        app = QtCore.QCoreApplication.instance()
        thread = self.thread()
        return not (app is None or thread is None
                    or thread is app.thread()
                    or thread is QtCore.QThread.currentThread()
                    or not thread.isRunning())

    @QtCore.Slot(object)
    def _run(self, job: Callable[[], None]) -> None:
        '''Run a job that another thread has handed over.'''
        try:
            job()
        except Exception:       # nobody waits for it
            logger.exception(f'{type(self).__name__}: a request failed')

    def _ask(self, function: Callable, *args: Any) -> Any:
        '''Return ``function(*args)``, run in the instrument's thread.'''
        if not self._isElsewhere():
            return function(*args)
        answer: Future = Future()

        def job() -> None:
            if not answer.set_running_or_notify_cancel():
                return
            try:
                answer.set_result(function(*args))
            except Exception as ex:
                answer.set_exception(ex)

        self._call.emit(job)
        while not wait([answer], timeout=0.5).done:
            if not self._isElsewhere() and answer.cancel():
                return function(*args)      # its thread has ended
        return answer.result()

    def later(self, job: Callable[[], None]) -> None:
        '''Run *job* in the thread of the instrument, and do not wait.

        An instrument that is not in a worker thread runs it at once.

        Parameters
        ----------
        job : Callable
            Function without arguments, such as ``startPolling``.
        '''
        self._call.emit(job)

    def flush(self) -> None:
        '''Wait until the instrument has done what was asked of it.

        Call it before the thread of the instrument is stopped, so that
        the last changes are not lost.
        '''
        self._ask(lambda: None)

    def _registerProperties(self) -> None:
        '''Register instrument properties.

        Called automatically by :meth:`__init__`.  No-op base
        implementation; concrete instruments override this to call
        :meth:`registerProperty` for each of their properties.
        Subclasses that extend the property set of a parent instrument
        should call ``super()._registerProperties()`` first.
        '''

    def _registerMethods(self) -> None:
        '''Register instrument methods.

        Called automatically by :meth:`__init__`.  No-op base
        implementation; concrete instruments override this to call
        :meth:`registerMethod` for each of their methods.
        Subclasses that extend the method set of a parent instrument
        should call ``super()._registerMethods()`` first.
        '''

    def registerProperty(self,
                         name: str,
                         getter: Callable = _AUTO,
                         setter: Callable | None = _AUTO,
                         ptype: type = float, **meta) -> None:
        '''Register a named instrument property.

        By default both getter and setter are auto-generated from the
        ``_name`` backing-attribute convention: the getter reads
        ``self._name`` and the setter writes ``ptype(value)`` back to
        ``self._name``.  Pass an explicit callable to override either,
        or pass ``setter=None`` to make the property read-only.

        Parameters
        ----------
        name : str
            Property name used with :meth:`get` and :meth:`set`.
        getter : callable, optional
            Zero-argument callable returning the current value.
            Default: ``lambda: getattr(self, f'_{name}')``.
        setter : callable or None, optional
            Single-argument callable that applies a new value.
            ``None`` marks the property read-only.
            Default: ``lambda v: setattr(self, f'_{name}', ptype(v))``.
        ptype : type, optional
            Python type of the property value (``int``, ``float``,
            ``bool``, or ``str``).  Used for default setter coercion
            and stored as metadata for UI generators.
            Default: ``float``.
        **meta :
            Metadata stored in the :class:`PropertySpec`
            (e.g. ``minimum``, ``maximum``, ``step``, ``unit``,
            ``choices``).
            ``readback=False`` tells :meth:`set` not to read the property
            back, for a getter that measures something other than what the
            setter sets, such as the output of a laser that is ramping.
        '''
        if getter is _AUTO:
            def _getter(): return getattr(self, f'_{name}')
            getter = _getter
        if setter is _AUTO:
            def _setter(v): return setattr(self, f'_{name}', ptype(v))
            setter = _setter
        known = {key: meta.pop(key) for key in (*_META, 'readback')
                 if key in meta}
        self._properties[name] = PropertySpec(
            getter, setter, ptype, **known, extra=meta)

    def registerMethod(self,
                       name: str,
                       method: Callable[[], None]) -> None:
        '''Register a named zero-argument callable.

        Registered methods can be invoked by name via :meth:`execute`.

        Parameters
        ----------
        name : str
            Method name used with :meth:`execute`.
        method : callable
            Zero-argument callable to invoke.
        '''
        self._methods[name] = method

    @property
    def properties(self) -> dict[str, PropertySpec]:
        '''The registered properties: a :class:`PropertySpec` for each name.

        ``'speed' in instrument.properties`` and
        ``instrument.properties['speed'].maximum`` tell what the
        instrument has; iterating gives the names, in the order in which
        they were registered.
        '''
        return dict(self._properties)

    @property
    def settings(self) -> Settings:
        '''The properties that can be set, and their values, as a dict.

        Save it and assign it later to put the instrument back as it was.
        :meth:`state` also has the properties that are read-only, such as
        a temperature.

        Assigning a dict applies each value through :meth:`set`, in the
        order of the dict, and waits until the instrument has them.

        A property that must not be restored, such as the emission of a
        laser or the speed of a stage, is named in the class attribute
        ``_VOLATILE``.  It is left out here, and is ignored in a dict that
        is assigned, which may come from a file of an older version.
        '''
        return self.state(name for name, spec in self.properties.items()
                          if spec.setter is not None
                          and name not in self._VOLATILE)

    @settings.setter
    def settings(self, settings: Settings) -> None:
        self._ask(self._writeSettings, settings)

    def _writeSettings(self, settings: Settings) -> None:
        for key, value in settings.items():
            if key not in self._VOLATILE:
                self._set(key, value)

    def isOpen(self) -> bool:
        '''Return whether the instrument can answer; ``True`` by default.'''
        return True

    def state(self, names: Iterable[str] | None = None) -> Settings:
        '''Return the current values of the properties, read together.

        A property that is unknown, or cannot be read now, is left out.
        Emits no signal.

        Parameters
        ----------
        names : iterable of str, optional
            Property names.  Default: all of them.

        Returns
        -------
        dict
            The value of each property that could be read; empty if the
            instrument is not open.
        '''
        if isinstance(names, str):
            raise TypeError(f'state() takes a list of names: [{names!r}]')
        return self._ask(self._state, names)

    def _state(self, names: Iterable[str] | None) -> Settings:
        if not self.isOpen():
            return {}
        properties = self.properties
        values = {name: properties[name].getter()
                  for name in (properties if names is None else names)
                  if name in properties}
        return {name: value for name, value in values.items()
                if value is not None}

    @property
    def methods(self) -> list[str]:
        '''Names of all registered instrument methods.'''
        return list(self._methods.keys())

    @QtCore.Slot(str)
    def get(self, key: str) -> PropertyValue | None:
        '''Return the current value of a registered property.

        Thread-safe Qt slot.  The registry lock is released before
        calling the getter, so the getter may safely call other
        instrument methods without deadlocking.  Emits
        :attr:`propertyValue` with the name and value.  Logs an error
        and returns ``None`` if the key is not registered.  Returns
        ``None`` if the instrument is closed.

        Parameters
        ----------
        key : str
            Registered property name.

        Returns
        -------
        PropertyValue or None
            Current value, or ``None`` if it cannot be read.
        '''
        return self._ask(self._get, key)

    def _get(self, key: str) -> PropertyValue | None:
        with QtCore.QMutexLocker(self.mutex):
            if key not in self._properties:
                logger.error(f'Unknown property: {key}')
                return None
            getter = self._properties[key].getter
        if not self.isOpen():
            logger.debug(f'The instrument is closed: {key} was not read')
            return None
        value = getter()
        self._announce(key, value)
        return value

    def _announce(self, key: str, value: PropertyValue | None) -> None:
        '''Emit :attr:`propertyValue`, unless a newer value is waiting.'''
        with QtCore.QMutexLocker(self.mutex):
            waiting = self._waiting.get(key, 0)
        if not waiting:
            self.propertyValue.emit(key, value)

    @QtCore.Slot(str, object)
    def set(self, key: str, value: PropertyValue) -> None:
        '''Set a registered property to the given value.

        Thread-safe Qt slot.  The registry lock is released before
        calling the setter, so the setter may safely call other
        instrument methods without deadlocking.  The value is then read
        back, and :attr:`propertyValue` is emitted with the value that the
        instrument has, which may not be *value*: an instrument may round
        or limit it.  If it cannot be read, or was registered with
        ``readback=False``, *value* is announced.  Logs a warning if the
        property is read-only or the instrument is closed, and an error if
        the key is not registered.

        Parameters
        ----------
        key : str
            Registered property name.
        value : PropertyValue
            New value to assign.
        '''
        if self._isElsewhere():
            with QtCore.QMutexLocker(self.mutex):
                self._waiting[key] = self._waiting.get(key, 0) + 1
            self._call.emit(partial(self._setLater, key, value))
        else:
            self._set(key, value)

    def _setLater(self, key: str, value: PropertyValue) -> None:
        with QtCore.QMutexLocker(self.mutex):
            self._waiting[key] -= 1
        self._set(key, value)

    def _set(self, key: str, value: PropertyValue) -> None:
        with QtCore.QMutexLocker(self.mutex):
            if key not in self._properties:
                logger.error(f'Unknown property: {key}')
                return
            spec = self._properties[key]
        if not self.isOpen():
            logger.warning(f'The instrument is closed: {key} was not set')
            return
        if spec.setter is None:
            logger.warning(f'Property {key!r} is read-only')
            return
        logger.debug(f'Setting {key}: {value}')
        spec.setter(value)
        actual = spec.getter() if spec.readback else None
        self._announce(key, value if actual is None else actual)

    def propertyMeta(self, name: str) -> dict:
        '''Return a copy of the metadata for a registered property.

        Returns an empty dict if *name* is not registered.
        Excludes the internal getter and setter callables.

        Parameters
        ----------
        name : str
            Registered property name.

        Returns
        -------
        dict
            Metadata dict (e.g. ``ptype``, ``minimum``, ``maximum``,
            ``step``, ``debounce``).
        '''
        with QtCore.QMutexLocker(self.mutex):
            if name not in self._properties:
                return {}
            spec = self._properties[name]
        return dict(ptype=spec.ptype, readonly=spec.setter is None,
                    **spec.meta)

    @QtCore.Slot(str)
    def execute(self, key: str) -> None:
        '''Call a registered method by name.

        Thread-safe Qt slot.  Logs an error if the key is not
        registered and a warning if the instrument is closed.

        Parameters
        ----------
        key : str
            Registered method name.
        '''
        if self._isElsewhere():
            self._call.emit(partial(self._execute, key))
        else:
            self._execute(key)

    def _execute(self, key: str) -> None:
        with QtCore.QMutexLocker(self.mutex):
            if key not in self._methods:
                logger.error(f'Unknown method: {key}')
                return
            method = self._methods[key]
        if not self.isOpen():
            logger.warning(f'The instrument is closed: {key} was not run')
            return
        method()


__all__ = ['PropertySpec', 'QAbstractInstrument', 'codes']
