'''The commands that each method sends, and what it makes of the answers.'''
import pytest
from tests.test_exchanges import connect

from QInstrument.instruments.IPGPhotonics.IPGLaser.instrument import QIPGLaser
from QInstrument.instruments.Novanta.Opus.instrument import QOpus
from QInstrument.instruments.PiezoDrive.PDUS210.instrument import QPDUS210
from QInstrument.instruments.PriorScientific.Proscan.fake import QFakeProscan
from QInstrument.instruments.PriorScientific.Proscan.instrument import QProscan
from QInstrument.instruments.StanfordResearch.DS345.instrument import QDS345
from QInstrument.instruments.StanfordResearch.SR830.instrument import QSR830
from QInstrument.instruments.StanfordResearch.SR844.instrument import QSR844


@pytest.mark.parametrize('cls, method, command', [
    (QDS345, 'reset', '*RST'),
    (QDS345, 'set_span_from_markers', 'MKSP'),
    (QDS345, 'set_markers_from_span', 'SPMK'),
    (QDS345, 'set_ttl', 'ATTL'),
    (QDS345, 'set_ecl', 'AECL'),
    (QSR830, 'reset', '*RST'),
    (QSR830, 'auto_gain', 'AGAN'),
    (QSR830, 'auto_reserve', 'ARSV'),
    (QSR830, 'auto_phase', 'APHS'),
    (QSR830, 'auto_offset_x', 'AOFF1'),
    (QSR830, 'auto_offset_y', 'AOFF2'),
    (QSR830, 'auto_offset_r', 'AOFF3'),
    (QSR844, 'reset', '*RST'),
    (QSR844, 'auto_gain', 'AGAN'),
    (QSR844, 'auto_close_reserve', 'ACRS'),
    (QSR844, 'auto_wide_reserve', 'AWRS'),
    (QSR844, 'auto_phase', 'APHS'),
])
def test_a_command_without_an_answer(cls, method, command, qtbot):
    device = connect(cls, {})
    getattr(device, method)()
    assert [sent.replace(' ', '') for sent in device._interface.sent] == [
        command]


@pytest.mark.parametrize('call, command, answer', [
    (lambda d: d.set_origin(), 'Z', '0'),
    (lambda d: d.move_to([1, 2]), 'G,1,2', 'R'),
    (lambda d: d.move_to([1, 2], relative=True), 'GR,1,2', 'R'),
    (lambda d: d.move_to_origin(), 'M', 'R'),
    (lambda d: d.stop(), 'I', 'R'),
    (lambda d: d.emergency_stop(), 'K', 'R'),
    (lambda d: d.stepLeft(), 'L', 'R'),
    (lambda d: d.stepRight(), 'R', 'R'),
    (lambda d: d.stepForward(), 'F', 'R'),
    (lambda d: d.stepBackward(), 'B', 'R'),
    (lambda d: d.stepUp(), 'U', 'R'),
    (lambda d: d.stepDown(), 'D', 'R'),
])
def test_a_proscan_acknowledges(call, command, answer, qtbot):
    device = connect(QProscan, {command: [answer]})
    assert call(device) is True
    assert device._interface.sent == [command]
    device = connect(QProscan, {})
    assert call(device) is False


def test_the_velocity_of_a_proscan(qtbot):
    device = connect(QProscan, {})
    device.set_velocity([10, -20])
    assert device._interface.sent == ['VS,10,-20']


def test_the_position_is_not_defined_while_a_proscan_moves(qtbot, caplog):
    device = connect(QProscan, {'$': ['1'], 'P,1,2': ['0']})
    assert device.set_position([1, 2]) is False
    assert device._interface.sent == ['$']
    assert 'moving' in caplog.text
    device = connect(QProscan, {'$': ['0'], 'P,1,2': ['0']})
    assert device.set_position([1, 2]) is True


def test_a_proscan_whose_queue_is_full(qtbot, caplog):
    device = connect(QProscan, {'VERSION': ['E18']})
    assert device.version() == ''
    assert 'E18' in caplog.text


@pytest.mark.parametrize('bits, limits', [
    ('00', None), ('01', (True, False, False, False)),
    ('08', (False, True, False, False)), ('30', (False, False, True, False)),
    ('C0', (False, False, False, True)), ('', None)])
def test_the_limits_of_a_proscan(bits, limits, qtbot):
    device = connect(QProscan, {'=': [bits], 'LMT': [bits]})
    assert device.triggered_limits() == limits
    assert device.active_limits() == limits


@pytest.mark.parametrize('name, command', [('flip', 'YD'), ('mirror', 'XD')])
def test_the_directions_of_a_proscan(name, command, qtbot):
    device = connect(QProscan, {})
    device.set(name, True)
    device.set(name, False)
    assert device._interface.sent == [f'{command},-1', f'{command},1']
    assert device.get(name) is False


def test_a_proscan_that_never_stops_talking(qtbot):
    device = connect(QProscan, {'?': ['line'] * 100})
    assert len(device.description()) == 32


@pytest.mark.parametrize('source, warns', [('0', False), ('1', True)])
def test_the_trigger_of_a_ds345(source, warns, qtbot, caplog):
    device = connect(QDS345, {'TSRC?': [source]})
    device.trigger()
    assert device._interface.sent[-1] == '*TRG'
    assert ('only effective' in caplog.text) is warns


def test_mute_keeps_the_amplitude_of_a_ds345(qtbot):
    device = connect(QDS345, {'AMPL? VP': ['1.50VP']})
    device.set('mute', True)
    device.set('mute', True)
    assert device.get('mute') is True
    device.set('mute', False)
    changes = [sent for sent in device._interface.sent if '?' not in sent]
    assert changes == ['AMPL 0.0VP', 'AMPL 1.5VP']


@pytest.mark.parametrize('cls, query, answer', [
    (QDS345, '*IDN?', 'StanfordResearchSystems,DS345,1,2'),
    (QSR830, '*IDN?', 'Stanford_Research_Systems,SR830,1,2'),
    (QSR844, '*IDN?', 'Stanford_Research_Systems,SR844,1,2'),
    (QProscan, 'COMP,0', '0'),
    (QPDUS210, 'DISABLE', 'FALSE'),
    (QOpus, 'VERSION?', 'MPC-D-1.0'),
    (QIPGLaser, 'RFV', 'RFV: 1.2.3'),
])
def test_identify(cls, query, answer, qtbot):
    assert connect(cls, {query: [answer]}).identify() is True
    assert connect(cls, {}).identify() is False


def test_the_limits_of_an_ipg_laser(qtbot, caplog):
    laser = connect(QIPGLaser, {'RFV': ['RFV: 1.2.3'], 'RNC': ['RNC: 10']})
    assert laser.identify()
    assert laser.get('minimum_current') == 10.
    laser.set('maximum_current', 40.)
    laser.set('maximum_current', 140.)
    assert laser.get('maximum_current') == 40.
    laser.set('current', 60.)
    assert 'SDC 40.0' in laser._interface.sent
    assert 'clamped' in caplog.text


@pytest.mark.parametrize('answer, power', [
    ('ROP: Off', 0.), ('ROP: Low', 0.1), ('ROP: 10.5', 10.5), ('', None)])
def test_the_power_of_an_ipg_laser(answer, power, qtbot):
    assert connect(QIPGLaser, {'ROP': [answer]}).get('power') == power


def test_the_faults_of_an_ipg_laser(qtbot):
    laser = connect(QIPGLaser, {'STA': [f'STA: {0x2 | 0x8}']})
    assert laser.fault_detail() == ['over-temperature',
                                    'excessive backreflection']


def test_the_limits_of_an_opus_laser(qtbot, caplog):
    laser = connect(QOpus, {})
    laser.set('maximum_power', 500.)
    laser.set('maximum_power', 5000.)
    laser.set('maximum_power', 0.)
    assert laser.get('maximum_power') == 500.
    laser.set('power', 900.)
    assert laser._interface.sent == ['POWER=500.0']
    assert 'clamped' in caplog.text


@pytest.mark.parametrize('answer, status', [
    ('ENABLED', True), ('DISABLED', False), ('', None)])
def test_the_status_of_an_opus_laser(answer, status, qtbot):
    assert connect(QOpus, {'STATUS?': [answer]}).get('status') is status


def test_the_switches_of_a_pdus210(qtbot):
    device = connect(QPDUS210, {'SAVE': ['OK']})
    device.set('enabled', True)
    device.set('enabled', False)
    device.set('phaseTracking', True)
    device.set('phaseTracking', False)
    sent = [s for s in device._interface.sent if not s.startswith('is')]
    assert sent == ['ENABLE', 'DISABLE', 'enPHASE', 'disPHASE']
    assert device.save() == 'OK'


def test_a_fake_proscan_moves(qtbot):
    stage = QFakeProscan()
    assert stage.move_to([10, 20])
    assert stage.move_to([1, 2], relative=True)
    assert stage.position() == [11, 22, 0]
    assert stage.set_position([5, 6, 7])
    assert stage.position() == [5, 6, 7]
    for reset in stage.set_origin, stage.move_to_origin:
        stage.move_to([1, 1])
        assert reset()
        assert stage.position() == [0, 0, 0]
    assert all((stage.stop(), stage.emergency_stop(), stage.stepLeft(),
                stage.stepRight(), stage.stepForward(), stage.stepBackward(),
                stage.stepUp(), stage.stepDown()))
    stage.set_velocity([1, 1])
    assert stage.status() == 0
    assert stage.active_limits() is None
    for lines in stage.description(), stage.stage(), stage.focus():
        assert lines[-1] == 'END'
