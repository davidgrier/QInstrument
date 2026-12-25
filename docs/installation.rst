Installation
============

Requirements
------------

- Python 3.11 or later
- A Qt binding: PyQt6 or PyQt5 (PySide6 is experimental)
- ``qtpy >= 2.0``
- ``numpy >= 1.20``

Install from PyPI
-----------------

.. code-block:: bash

   pip install 'QInstrument[pyqt6]'

A Qt binding is not installed unless it is asked for: use ``pyqt6``,
``pyqt5`` or ``pyside6``, or plain ``QInstrument`` if you have one.

Installing from PyPI also places a ``qinstrument`` command on your
PATH that launches the rack application.

Optional extras
~~~~~~~~~~~~~~~

The :class:`~QInstrument.lib.QInstrumentTree.QInstrumentTree`
parameter-tree inspector requires ``pyqtgraph``:

.. code-block:: bash

   pip install 'QInstrument[pyqt6,tree]'

Install from source
-------------------

.. code-block:: bash

   git clone https://github.com/davidgrier/QInstrument
   cd QInstrument
   python -m venv .qi
   source .qi/bin/activate
   pip install -e ".[dev]"
