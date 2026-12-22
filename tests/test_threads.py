'''An instrument in a worker thread, as widgets and trees use it.'''
import threading
import time

import pytest
from qtpy import QtCore, QtWidgets
from QInstrument.lib.QInstrumentTree import QInstrumentTree
from QInstrument.lib.QInstrumentWidget import QInstrumentWidget
from QInstrument.lib.QSerialInstrument import QSerialInstrument


class SlowInstrument(QSerialInstrument):
    '''Takes a while to set x, which it rounds and limits to 5.'''

    DELAY = 0.2

    def __init__(self):
        self.level = 1.
        self.calls = []         # (what, in the main thread?)
        super().__init__()

    def isOpen(self):
        return True

    def close(self):
        pass

    def note(self, what):
        main = threading.current_thread() is threading.main_thread()
        self.calls.append((what, main))

    def _registerProperties(self):
        self.registerProperty('x', getter=self.read, setter=self.write)
        self.registerProperty('bad', getter=lambda: 0., setter=self.fail)

    def _registerMethods(self):
        self.registerMethod('reset', lambda: self.note('reset'))

    def read(self):
        self.note('get')
        return self.level

    def write(self, value):
        self.note(f'set {value:g}')
        time.sleep(self.DELAY)
        self.level = min(float(round(value)), 5.)

    def fail(self, value):
        raise ValueError('refused')


class XWidget(QInstrumentWidget):

    INSTRUMENT = SlowInstrument

    UIFILE = 'X.ui'


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))


@pytest.fixture
def device(qtbot):
    device = SlowInstrument()
    thread = QtCore.QThread()
    device.moveToThread(thread)
    thread.start()
    yield device
    thread.quit()
    assert thread.wait(5000)


@pytest.fixture
def tree(qtbot):
    tree = QInstrumentTree(device=SlowInstrument())
    tree.show()
    tree._device.flush()
    qtbot.wait(20)
    tree._device.calls.clear()
    yield tree
    tree.close()


def test_set_does_not_wait(device):
    start = time.monotonic()
    device.set('x', 3.)
    assert time.monotonic() - start < device.DELAY / 2
    device.flush()
    assert device.calls == [('set 3', False), ('get', False)]


def test_get_waits_for_the_changes_before_it(device):
    device.set('x', 2.)
    device.set('x', 3.)
    assert device.get('x') == 3.
    assert not any(main for _, main in device.calls)


def test_order_is_kept(device):
    device.set('x', 2.)
    device.execute('reset')
    device.set('x', 3.)
    device.flush()
    assert [what for what, _ in device.calls if what != 'get'] == [
        'set 2', 'reset', 'set 3']


def test_the_state_is_read_in_the_worker(device):
    device.calls.clear()
    assert device.state(['x']) == {'x': 1.}
    assert device.calls == [('get', False)]


def test_settings_run_in_the_worker(device):
    device.settings = {'x': 4.}
    assert device.settings['x'] == 4.
    assert not any(main for _, main in device.calls)


def test_only_the_newest_value_is_announced(qtbot, device):
    values = []
    device.propertyValue.connect(lambda name, value: values.append(value))
    device.set('x', 2.)
    device.set('x', 7.)
    device.flush()
    qtbot.wait(20)
    assert values == [5.]


def test_readback_can_be_declined(qtbot):
    device = SlowInstrument()
    device.registerProperty('power', getter=lambda: 0.,
                            setter=lambda v: None, readback=False)
    with qtbot.waitSignal(device.propertyValue) as signal:
        device.set('power', 7.)
    assert signal.args == ['power', 7.]


def test_failure_does_not_stop_the_worker(device, caplog):
    device.set('bad', 1.)
    device.set('x', 2.)
    assert device.get('x') == 2.
    assert 'a request failed' in caplog.text


def test_get_passes_an_exception_on(device):
    device.registerProperty('broken', getter=lambda: 1 / 0, setter=None)
    with pytest.raises(ZeroDivisionError):
        device.get('broken')


def test_request_is_answered_when_the_thread_ends(qtbot):
    '''A request that the thread never reaches must not wait forever.'''
    device = SlowInstrument()
    thread = QtCore.QThread()
    device.moveToThread(thread)
    thread.start()
    device.set('x', 2.)         # keeps the thread busy...
    while not device.calls:
        time.sleep(0.01)
    thread.quit()               # ...so that it ends before the request
    assert device.get('x') == 2.
    assert thread.wait(5000)


def test_exchanges_are_not_mixed_up(device, monkeypatch):
    '''Two threads that ask at once each get their own reply.'''
    sent = []

    def transmit(data):
        assert threading.current_thread() is not threading.main_thread()
        sent.append(data)
        time.sleep(0.002)

    monkeypatch.setattr(device._interface, 'transmit', transmit)
    monkeypatch.setattr(device._interface, 'receive',
                        lambda eol, raw: sent[-1])
    wrong = []

    def ask(name):
        for n in range(30):
            query = f'{name}{n}'
            if device.handshake(query) != query:
                wrong.append(query)

    other = threading.Thread(target=ask, args=('b',))
    other.start()
    ask('a')
    other.join()
    assert wrong == []
    assert len(sent) == 60


def test_tree_does_not_freeze_and_shows_the_truth(qtbot, tree):
    start = time.monotonic()
    tree._params['x'].setValue(7.4)
    assert time.monotonic() - start < SlowInstrument.DELAY / 2
    qtbot.waitUntil(lambda: tree._params['x'].value() == 5., timeout=3000)
    assert tree._device.calls == [('set 7.4', False), ('get', False)]


def test_closing_the_tree_keeps_the_last_change(tree):
    tree._params['x'].setValue(3.)
    tree.close()
    assert tree._device.level == 3.


@pytest.fixture
def widget(qtbot, monkeypatch):
    def loadUi(path, parent):
        parent.x = QtWidgets.QDoubleSpinBox(parent)
        parent.x.setObjectName('x')

    monkeypatch.setattr('qtpy.uic.loadUi', loadUi)
    widget = XWidget(device=SlowInstrument())
    widget.show()
    widget.device.flush()
    qtbot.wait(20)
    yield widget
    widget.close()


def test_widget_shows_and_announces_the_truth(qtbot, widget):
    start = time.monotonic()
    with qtbot.waitSignal(widget.propertyChanged, timeout=3000) as signal:
        widget.x.setValue(7.4)
        assert time.monotonic() - start < SlowInstrument.DELAY / 2
    assert signal.args == ['x', 5.]
    assert widget.x.value() == 5.
