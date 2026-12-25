'''The Python examples of the README and the guides run.

No hardware is looked for: there are no serial ports here.
'''
import importlib
import importlib.util
import re
import sys
import textwrap
import types
from pathlib import Path

import pytest
from qtpy import QtWidgets

from QInstrument.instruments.StanfordResearch.DS345.instrument import QDS345
from QInstrument.instruments.StanfordResearch.DS345.tree import QDS345Tree
from QInstrument.lib.QInstrumentTree import QInstrumentTree

ROOT = Path(__file__).resolve().parent.parent
GUIDES = ['README.md', 'docs/quickstart.rst', 'docs/add_instrument.rst']
MODEL = 'QInstrument.instruments.AcmeSystems.Model1000'

UI = '''<ui version="4.0"><class>Form</class>
<widget class="QWidget" name="Form"><layout class="QVBoxLayout" name="box">
<item><widget class="QDoubleSpinBox" name="voltage"/></item>
<item><widget class="QDoubleSpinBox" name="current"/></item>
<item><widget class="QPushButton" name="reset"/></item>
</layout></widget></ui>'''


def blocks(page: str) -> list[str]:
    '''Return the Python examples of *page*.'''
    text = (ROOT / page).read_text('utf-8')
    if page.endswith('.md'):
        return re.findall(r'```python\n(.*?)```', text, re.DOTALL)
    found = re.findall(r'^ *\.\. code-block:: python\n\n((?: +.*\n|\n)+)',
                       text, re.MULTILINE)
    return [textwrap.dedent(block) for block in found]


@pytest.fixture(autouse=True)
def bench(qtbot, tmp_path, monkeypatch):
    '''No serial ports, and no settings of an earlier test.'''
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    module = importlib.import_module('QInstrument.lib.QSerialInstrument')
    monkeypatch.setattr(module, 'QSerialPortInfo',
                        types.SimpleNamespace(availablePorts=lambda: []))


def run(code: str, names: dict) -> None:
    '''Run a program, with the application of the tests, for a moment.'''
    code = code.replace('QApplication([])', 'QApplication.instance()')
    code = code.replace('app.exec()', 'app.processEvents()')
    try:
        exec(compile(code, '<example>', 'exec'), names)
    finally:
        for value in list(names.values()):
            if isinstance(value, QtWidgets.QWidget):
                value.close()


@pytest.mark.parametrize('page, code', [
    pytest.param(page, code, id=f'{Path(page).stem}-{n}')
    for page in GUIDES[:2] for n, code in enumerate(blocks(page))
    if not code.startswith('self.')])       # a line of a method
def test_an_example_runs(page, code, caplog):
    run(code, dict(QDS345=QDS345, QDS345Tree=QDS345Tree,
                   QInstrumentTree=QInstrumentTree))
    assert 'unrecognised' not in caplog.text


@pytest.fixture
def tutorial(tmp_path, monkeypatch):
    '''The package that the tutorial writes.'''
    for name in (MODEL.rpartition('.')[0], MODEL):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    for name, text in (('instrument', 'class QModel1000('),
                       ('fake', 'class QFakeModel1000('),
                       ('widget', 'class QModel1000Widget('),
                       ('tree', 'class QModel1000Tree(')):
        module = types.ModuleType(f'{MODEL}.{name}')
        module.__file__ = str(tmp_path / f'{name}.py')
        monkeypatch.setitem(sys.modules, module.__name__, module)
        code = next(b for b in blocks(GUIDES[2]) if text in b)
        exec(compile(code, module.__file__, 'exec'), vars(module))
        for public in module.__all__:
            setattr(sys.modules[MODEL], public, getattr(module, public))
    (tmp_path / 'Model1000Widget.ui').write_text(UI)
    return sys.modules[MODEL]


def test_the_instrument_of_the_tutorial_works(tutorial, qtbot, caplog):
    fake = tutorial.QFakeModel1000()
    assert fake.state() == {'voltage': 0., 'speed': 0, 'current': 0.5}
    real = tutorial.QModel1000()
    for name, spec in real.properties.items():
        assert fake.properties[name].unit == spec.unit
        assert fake.properties[name].choices == spec.choices
    for view in (tutorial.QModel1000Widget, tutorial.QModel1000Tree):
        qtbot.addWidget(view(device=fake))
    assert not caplog.records


def test_the_program_of_the_tutorial_runs(tutorial):
    code = next(b for b in blocks(GUIDES[2]) if 'app.exec()' in b)
    run(code, {})


@pytest.mark.parametrize('page', GUIDES)
def test_a_module_that_is_run_exists(page):
    text = (ROOT / page).read_text('utf-8')
    for name in re.findall(r'python -m (QInstrument[\w.]*)', text):
        if not name.startswith(MODEL):
            assert importlib.util.find_spec(name), name
