import logging
import os
import pytest
from unittest.mock import patch

import lib.QSerialInterface as module
from lib.QSerialInterface import QSerialInterface


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def iface(qtbot):
    '''QSerialInterface with no port opened, newline EOL.'''
    return QSerialInterface(eol='\n')


@pytest.fixture
def iface_crlf(qtbot):
    '''QSerialInterface with no port opened, CRLF EOL.'''
    return QSerialInterface(eol='\r\n')


@pytest.fixture
def iface_fast(qtbot):
    '''QSerialInterface with 1 ms timeout for timeout tests.'''
    return QSerialInterface(eol='\n', timeout=1)


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------

class TestInitialization:

    def test_eol_str_encoded(self, qtbot):
        iface = QSerialInterface(eol='\n')
        assert iface.eol == b'\n'

    def test_eol_bytes_unchanged(self, qtbot):
        iface = QSerialInterface(eol=b'\r\n')
        assert iface.eol == b'\r\n'

    def test_timeout_default(self, qtbot):
        iface = QSerialInterface()
        assert iface.timeout == 100

    def test_timeout_explicit(self, qtbot):
        iface = QSerialInterface(timeout=500)
        assert iface.timeout == 500

    def test_not_open_on_construction(self, qtbot):
        iface = QSerialInterface()
        assert not iface.isOpen()


# ---------------------------------------------------------------------------
# transmit
# ---------------------------------------------------------------------------

class TestTransmit:

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'write')
    @patch.object(QSerialInterface, 'flush')
    def test_str_encoded_and_eol_appended(
            self, mock_flush, mock_write, mock_open, iface):
        iface.transmit('FREQ?')
        mock_write.assert_called_once_with(b'FREQ?\n')
        mock_flush.assert_called_once()

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'write')
    @patch.object(QSerialInterface, 'flush')
    def test_bytes_passed_through_without_eol(
            self, mock_flush, mock_write, mock_open, iface):
        iface.transmit(b'\x01\x02\x03')
        mock_write.assert_called_once_with(b'\x01\x02\x03')

    @patch.object(QSerialInterface, 'isOpen', return_value=False)
    def test_closed_logs_warning(self, mock_open, iface, caplog):
        with caplog.at_level(logging.WARNING):
            iface.transmit('FREQ?')
        assert 'not open' in caplog.text

    @patch.object(QSerialInterface, 'isOpen', return_value=False)
    @patch.object(QSerialInterface, 'write')
    def test_closed_does_not_write(self, mock_write, mock_open, iface):
        iface.transmit('FREQ?')
        mock_write.assert_not_called()


# ---------------------------------------------------------------------------
# receive
# ---------------------------------------------------------------------------

class TestReceive:

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'HELLO\n')
    def test_strips_eol(self, mock_read, mock_avail, iface):
        assert iface.receive() == 'HELLO'

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'HELLO\r\n')
    def test_multibyte_eol_stripped(self, mock_read, mock_avail, iface_crlf):
        assert iface_crlf.receive() == 'HELLO'

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'HELLO\n')
    def test_raw_returns_bytes(self, mock_read, mock_avail, iface):
        assert iface.receive(raw=True) == b'HELLO'

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=False)
    def test_timeout_returns_empty_string(self, mock_avail, iface_fast):
        assert iface_fast.receive() == ''

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=False)
    def test_timeout_logs(self, mock_avail, iface_fast, caplog):
        with caplog.at_level(logging.DEBUG):
            iface_fast.receive()
        assert 'Timeout' in caplog.text

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'DATA\r')
    def test_override_eol(self, mock_read, mock_avail, iface):
        assert iface.receive(eol='\r') == 'DATA'

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'DATA\r')
    def test_override_eol_as_bytes(self, mock_read, mock_avail, iface):
        assert iface.receive(eol=b'\r') == 'DATA'

    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'A\nB\nC')
    def test_returns_up_to_first_eol(self, mock_read, mock_avail, iface):
        assert iface.receive() == 'A'


# ---------------------------------------------------------------------------
# readn
# ---------------------------------------------------------------------------

class TestReadn:

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'ABCDE')
    def test_trims_to_n(self, mock_read, mock_avail, mock_open, iface):
        assert iface.readn(3) == b'ABC'

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    @patch.object(QSerialInterface, 'readAll', return_value=b'AB')
    def test_exact_match(self, mock_read, mock_avail, mock_open, iface):
        assert iface.readn(2) == b'AB'

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'bytesAvailable',
                  side_effect=[True, False, False])
    @patch.object(QSerialInterface, 'readAll', return_value=b'AB')
    def test_timeout_returns_partial(
            self, mock_read, mock_avail, mock_open, iface_fast, caplog):
        with caplog.at_level(logging.WARNING):
            result = iface_fast.readn(5)
        assert result == b'AB'
        assert 'Timeout' in caplog.text

    @patch.object(QSerialInterface, 'isOpen', return_value=False)
    def test_closed_returns_empty(self, mock_open, iface):
        assert iface.readn(3) == b''


# ---------------------------------------------------------------------------
# open
# ---------------------------------------------------------------------------

class TestOpen:

    def test_none_port_returns_false(self, iface):
        assert iface.open(None) is False


# ---------------------------------------------------------------------------
# readn keeps what it was not asked for
# ---------------------------------------------------------------------------

class TestReadnSurplus:

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    def test_successive_reads_see_every_byte(self, mock_avail, mock_open,
                                             iface):
        with patch.object(QSerialInterface, 'readAll',
                          side_effect=[b'#40004ABCD\n']):
            assert iface.readn(2) == b'#4'
            assert iface.readn(4) == b'0004'
            assert iface.readn(4) == b'ABCD'
            assert iface.readn(1) == b'\n'

    @patch.object(QSerialInterface, 'isOpen', return_value=True)
    @patch.object(QSerialInterface, 'bytesAvailable', return_value=True)
    def test_transmit_drops_the_surplus(self, mock_avail, mock_open, iface):
        with patch.object(QSerialInterface, 'readAll',
                          side_effect=[b'ABCDE', b'xy']), \
                patch.object(QSerialInterface, 'write'), \
                patch.object(QSerialInterface, 'flush'):
            assert iface.readn(2) == b'AB'
            iface.transmit('NEXT?')
            assert iface.readn(2) == b'xy'


# ---------------------------------------------------------------------------
# A real (pseudo) terminal
# ---------------------------------------------------------------------------

class TestLateReply:

    @pytest.fixture
    def line(self, qtbot):
        '''Return an open interface and the instrument's end of the line.'''
        pty = pytest.importorskip('pty')
        tty = pytest.importorskip('tty')
        instrument, port = pty.openpty()
        tty.setraw(port)
        iface = QSerialInterface(os.ttyname(port), eol='\n')
        assert iface.isOpen()
        yield iface, instrument
        iface.close()
        os.close(port)
        os.close(instrument)

    def test_a_late_reply_is_not_the_reply_to_the_next_command(self, line):
        iface, instrument = line
        os.write(instrument, b'late\n')
        iface.transmit('PHAS?')
        assert os.read(instrument, 100) == b'PHAS?\n'
        os.write(instrument, b'45\n')
        assert iface.receive() == '45'

    def test_a_reply_of_several_lines_is_read_line_by_line(self, line):
        iface, instrument = line
        iface.transmit('TIMERS?')
        os.write(instrument, b'one\n')
        assert iface.receive() == 'one'
        os.write(instrument, b'two\n')
        assert iface.receive() == 'two'
