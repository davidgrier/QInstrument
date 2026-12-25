'''The worker thread of an instrument that a widget or a tree shows.'''
from __future__ import annotations

from typing import TYPE_CHECKING

from qtpy import QtCore, QtGui, QtWidgets

if TYPE_CHECKING:
    from QInstrument.lib.QSerialInstrument import QSerialInstrument


def start_thread(view: QtWidgets.QWidget,
                 device: QSerialInstrument) -> QtCore.QThread:
    '''Move *device* to a thread of its own, which ends with *view*.

    The view ends the thread when it is closed.  A view that is deleted
    without being closed, with the window that it is part of, ends it
    here: Qt ends the program if a thread is deleted while it runs.

    Parameters
    ----------
    view : QtWidgets.QWidget
        What shows the instrument.
    device : QSerialInstrument
        Instrument to move.

    Returns
    -------
    QtCore.QThread
        The thread, which is running.
    '''
    thread = QtCore.QThread()       # no parent, which would delete it
    device.moveToThread(thread)
    thread.start()
    view.destroyed.connect(lambda *_: stop_thread(thread, device))
    return thread


def stop_thread(thread: QtCore.QThread, device: QSerialInstrument) -> None:
    '''Finish what was asked of *device*, and end its thread.

    Does nothing if the thread has ended.

    Parameters
    ----------
    thread : QtCore.QThread
        Thread that :func:`start_thread` returned.
    device : QSerialInstrument
        Instrument that lives in it.
    '''
    try:
        if not thread.isRunning():
            return
    except RuntimeError:            # already deleted: Python is ending
        return
    stopPolling = getattr(device, 'stopPolling', None)
    if stopPolling is not None:
        stopPolling()               # only sets a flag
    device.flush()                  # the last changes are not lost
    thread.quit()
    thread.wait()


def close_view(view: QtWidgets.QWidget) -> None:
    '''Send *view* the event that a window gets when it is closed.

    Qt does not send it to the widgets in a window.

    Parameters
    ----------
    view : QtWidgets.QWidget
        Widget or tree that saves its settings when it is closed.
    '''
    QtCore.QCoreApplication.sendEvent(view, QtGui.QCloseEvent())


__all__ = ['close_view', 'start_thread', 'stop_thread']
