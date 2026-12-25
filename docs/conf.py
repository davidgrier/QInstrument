'''Sphinx configuration for QInstrument.'''

import os
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _get_version
from pathlib import Path

# Use Qt's offscreen platform so Qt classes can be imported by autodoc
# without a display (required on ReadTheDocs and other headless build hosts).
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

# The repository is the package, so its parent goes on the path: autodoc then
# imports QInstrument without an editable install.  Qt and pyqtgraph are
# imported too, not mocked: a class cannot be derived from a mock and keep
# its documentation.  Install the extras docs, tree and pyqt6.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

# -- Project information -----------------------------------------------------

project = 'QInstrument'
author = 'David G. Grier'
copyright = '2022–2026, David G. Grier'
try:
    release = _get_version('QInstrument')
except PackageNotFoundError:
    release = ''

# -- General configuration ---------------------------------------------------

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.intersphinx',
    'sphinx.ext.viewcode',
    'sphinx_autodoc_typehints',
]

# Napoleon settings for NumPy-style docstrings
napoleon_numpy_docstring = True
napoleon_google_docstring = False
napoleon_use_param = False
napoleon_use_rtype = False

# autodoc settings
autodoc_member_order = 'bysource'
autodoc_default_options = {
    'undoc-members': False,
    'show-inheritance': True,
}

# intersphinx: link to external package docs
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'numpy':  ('https://numpy.org/doc/stable', None),
    'pyqtgraph': ('https://pyqtgraph.readthedocs.io/en/latest', None),
}

exclude_patterns = ['_build']

# Suppress unresolvable forward references for inner classes (e.g.
# QLedWidget.Color) and the sphinx_autodoc_typehints forward_reference
# category in general.
suppress_warnings = ['sphinx_autodoc_typehints.forward_reference']


def _skip_signal_docstring(app, what, name, obj, options, lines):
    '''Clear per-attribute docstrings for Qt Signal class attributes.

    Signals are documented in their class docstrings' Signals sections;
    per-attribute autodoc adds only noise.

    The docstring of a ``pyqtSignal``, ``pyqtSignal(*types, ...)``, is no
    valid RST.  A signal that has a ``#:`` comment keeps it.
    '''
    if any('pyqtSignal(' in line for line in lines):
        lines.clear()


def setup(app):
    '''Suppress spurious duplicate-object warnings from Sphinx 8.x.

    Sphinx 8.x's ObjectDescription generates class member directives both
    inside the class body (via parse_content_to_nodes) and as a separate
    top-level list.  This causes every method/attribute to be registered
    twice, triggering "duplicate object description" warnings.  The fix
    marks the second registration as an alias so it silently defers to the
    first without emitting a warning.
    '''
    from sphinx.domains.python import PythonDomain
    _orig = PythonDomain.note_object
    _seen = {}

    def _dedup(self, name, objtype, node_id, aliased=False, location=None):
        if not aliased and name in _seen:
            return _orig(self, name, objtype, node_id, aliased=True,
                         location=location)
        if not aliased:
            _seen[name] = self.env.docname
        return _orig(self, name, objtype, node_id, aliased, location)

    PythonDomain.note_object = _dedup
    app.connect('autodoc-process-docstring', _skip_signal_docstring)

# -- HTML output -------------------------------------------------------------

html_theme = 'pydata_sphinx_theme'
html_title = 'QInstrument'
html_static_path = ['_static']
html_css_files = ['nyu.css']

html_theme_options = {
    'github_url': 'https://github.com/davidgrier/QInstrument',
    'show_toc_level': 2,
    'navigation_with_keys': True,
    'show_nav_level': 2,
    'navbar_end': ['navbar-icon-links', 'theme-switcher'],
    'footer_start': ['copyright'],
    'footer_end': ['sphinx-version'],
}

html_sidebars = {'**': []}
