import logging
from functools import partial
from typing import Literal, TypeVar, overload, ClassVar

from qtpy import QtCore
from qtpy.QtSerialPort import QSerialPort, QSerialPortInfo
from QInstrument.lib.QAbstractInstrument import QAbstractInstrument
from QInstrument.lib.QSerialInterface import QSerialInterface


logger = logging.getLogger(__name__)

_T = TypeVar('_T', bound='QSerialInstrument')


class QSerialInstrument(QAbstractInstrument):
    '''Base class for instruments connected via serial ports.

    Extends :class:`QAbstractInstrument` with a serial transport layer
    and command-response communication helpers.  Holds a
    :class:`QSerialInterface` by composition and delegates raw I/O
    through it.  Concrete instrument classes inherit from this, declare
    a :attr:`comm` class attribute with serial parameters, and override
    :meth:`identify` to verify the connected device.

    The full communication API available to concrete instruments is:

    - :meth:`transmit` — send a command with no response expected
    - :meth:`handshake` — send a command and return the raw response
    - :meth:`expect` — send a command and test the response string
    - :meth:`getValue` — send a command and return a typed value
    - :meth:`readn` — read an exact number of bytes (binary responses)

    An exchange (a command and its reply) runs as a whole in the thread
    that the instrument lives in, whichever thread asks for it.

    All five methods are defined here.  A future transport subclass
    (e.g. ``QGPIBInstrument``) would provide the same API over a
    different physical layer.

    Attributes
    ----------
    comm : dict
        Serial parameters passed to :class:`QSerialInterface` on
        construction.  Subclasses define this as a class attribute using
        the enum aliases re-exported here (e.g.
        ``baudRate=QSerialInstrument.BaudRate.Baud9600``).
    BaudRate : type
        Alias for ``QSerialPort.BaudRate``.
    DataBits : type
        Alias for ``QSerialPort.DataBits``.
    StopBits : type
        Alias for ``QSerialPort.StopBits``.
    Parity : type
        Alias for ``QSerialPort.Parity``.
    FlowControl : type
        Alias for ``QSerialPort.FlowControl``.
    '''

    # Re-export serial enum types for convenient access in subclasses
    BaudRate = QSerialInterface.BaudRate
    DataBits = QSerialInterface.DataBits
    StopBits = QSerialInterface.StopBits
    Parity = QSerialInterface.Parity
    FlowControl = QSerialInterface.FlowControl

    comm: ClassVar[dict] = {}

    def __init__(self, portName: str | None = None, **kwargs) -> None:
        super().__init__()
        args = self.comm | kwargs
        self._interface = QSerialInterface(parent=self, **args)
        self._identified = False
        self._interface.errorOccurred.connect(self._onPortError)
        if portName:
            self.open(portName)

    def __repr__(self) -> str:
        name = self.__class__.__name__
        port = (self._interface.portName() if self.isOpen()
                else 'not connected')
        return f'{name}({port})'

    def identify(self) -> bool:
        '''Return True if the connected device is the expected instrument.

        The base implementation always returns ``True``.  Subclasses
        should override this to query the device and verify its identity.

        Returns
        -------
        bool
            ``True`` if the device is recognized, ``False`` otherwise.
        '''
        return True

    def open(self, portName: str) -> bool:
        '''Open a specific serial port and verify the connected device.

        Opens *portName* via the interface, then calls :meth:`identify`.
        Closes the port and returns ``False`` if identification fails.

        Parameters
        ----------
        portName : str
            Serial port name without the system path prefix
            (e.g. ``'ttyUSB0'``, ``'COM1'``).

        Returns
        -------
        bool
            ``True`` if the port is open and the device identified.
        '''
        if not self._interface.open(portName):
            return False
        if not self.identify():
            logger.debug(f'Device on {portName} is not '
                         f'{self.__class__.__name__}')
            self._interface.close()
        self._identified = self._interface.isOpen()
        return self._identified

    def isOpen(self) -> bool:
        '''Return True if the serial interface is currently open.'''
        return self._interface.isOpen()

    def close(self) -> None:
        '''Close the serial interface.'''
        self._identified = False
        self._interface.close()

    @QtCore.Slot(QSerialPort.SerialPortError)
    def _onPortError(self, error: QSerialPort.SerialPortError) -> None:
        '''Close the instrument if its port has gone, and say so once.

        The port repeats the error until it is closed.  An instrument that
        is switched off is not lost: its port is still there.
        '''
        if (error != QSerialPort.SerialPortError.ResourceError
                or not self._identified):
            return
        port = self._interface.portName()
        reason = self._interface.errorString()
        stopPolling = getattr(self, 'stopPolling', None)
        if stopPolling is not None:
            stopPolling()
        self.close()
        logger.error(f'{type(self).__name__}: {port} was lost: {reason}')
        self.lost.emit(reason)

    def find(self: _T) -> _T:
        '''Scan all available serial ports to locate the instrument.

        Calls :meth:`open` on each port returned by
        ``QSerialPortInfo.availablePorts()`` until one succeeds.

        Returns
        -------
        Instance of the calling class
            The instance itself, whether or not a device was found.
            Call :meth:`isOpen` to check the result.
        '''
        for port in QSerialPortInfo.availablePorts():
            portName = port.portName()
            logger.debug(f'Trying {portName}')
            if self.open(portName):
                break
        else:
            logger.error(f'Could not find {self.__class__.__name__}')
        return self

    def transmit(self, data: str | bytes) -> None:
        '''Transmit data to the instrument via the serial interface.

        Parameters
        ----------
        data : str | bytes
            Data to send.  See :meth:`QSerialInterface.transmit`.
        '''
        self._ask(self._interface.transmit, data)

    @overload
    def receive(self, eol: str | bytes | None = None, *,
                raw: Literal[True]) -> bytes: ...

    @overload
    def receive(self, eol: str | bytes | None = None,
                raw: Literal[False] = False) -> str: ...

    @overload
    def receive(self, eol: str | bytes | None = None,
                raw: bool = False) -> str | bytes: ...

    def receive(self, eol: str | bytes | None = None,
                raw: bool = False) -> str | bytes:
        '''Read a response from the instrument via the serial interface.

        Parameters
        ----------
        eol : str | bytes | None, optional
            End-of-line sequence.  See :meth:`QSerialInterface.receive`.
        raw : bool, optional
            If ``True``, return ``bytes`` rather than ``str``.

        Returns
        -------
        str | bytes
            Response from the instrument.
        '''
        return self._ask(self._interface.receive, eol, raw)

    def readn(self, n: int = 1) -> bytes:
        '''Read exactly *n* bytes from the instrument.

        For binary responses that cannot be framed by an end-of-line
        sequence.  See :meth:`QSerialInterface.readn`.

        Parameters
        ----------
        n : int
            Number of bytes to read.  Default: ``1``.

        Returns
        -------
        bytes
            The bytes received; shorter than *n* if the read timed out.
        '''
        return self._ask(self._interface.readn, n)

    def handshake(self, data: str, **kwargs) -> str:
        '''Transmit a command and return the instrument's response.

        Parameters
        ----------
        data : str
            Command string to send to the instrument.
        **kwargs :
            Passed through to :meth:`receive` (``eol``).

        Returns
        -------
        str
            Stripped response string from the instrument.
        '''
        return self._ask(partial(self._handshake, data, **kwargs))

    def _handshake(self, data: str, **kwargs) -> str:
        self.transmit(data)
        response = self.receive(**kwargs)
        if isinstance(response, bytes):
            response = response.decode('utf-8', errors='replace')
        return response.strip()

    def expect(self, query: str, response: str, **kwargs) -> bool:
        '''Return True if the instrument's response contains *response*.

        Parameters
        ----------
        query : str
            Command string to send to the instrument.
        response : str
            Substring expected in the instrument's reply.
        **kwargs :
            Passed through to :meth:`receive`.

        Returns
        -------
        bool
            ``True`` if *response* appears in the instrument's reply.
        '''
        return response in self.handshake(query, **kwargs)

    def getValue(self, query: str,
                 dtype: type = float
                 ) -> QAbstractInstrument.PropertyValue | None:
        '''Query the instrument and return a typed value.

        Parameters
        ----------
        query : str
            Command string that elicits a single-value response.
        dtype : type, optional
            Converts the response string to the desired type.
            Default: ``float``.  ``bool`` expects a number, usually
            ``0`` or ``1``.

        Returns
        -------
        PropertyValue or None
            Value converted by *dtype*, or ``None`` if conversion fails.
        '''
        response = self.handshake(query)
        try:
            value = (bool(int(response)) if dtype is bool
                     else dtype(response))
        except (ValueError, TypeError):
            value = None
        return value

    @classmethod
    def example(cls, portname: str | None = None) -> None:
        '''Connect to an instrument and print its current settings.

        Creates a ``QCoreApplication``, opens the instrument on *portname*
        (or auto-detects it with :meth:`find` when *portname* is ``None``),
        then prints the instrument repr.

        Intended to be run from ``__main__`` in each instrument module:

        .. code-block:: python

            if __name__ == '__main__':
                QMyInstrument.example()

        Parameters
        ----------
        portname : str | None, optional
            Serial port to open (e.g. ``'/dev/ttyUSB0'``).
            If ``None``, all available ports are scanned via :meth:`find`.
        '''
        from qtpy.QtCore import QCoreApplication
        if QCoreApplication.instance() is None:
            QCoreApplication([])
        instrument = cls().find() if portname is None else cls(portname)
        if not instrument.isOpen():
            print(f'{cls.__name__}: instrument not found.')
            return
        print(instrument)


__all__ = ['QSerialInstrument']
