# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `QReadout` shows a measured value with its unit as plain text.
- `later(job)` runs a function in the thread of the instrument: `device.later(device.startPolling)` starts to poll.
- A property is also an attribute, as in QVideo: `lockin.frequency = 1000.` is `lockin.set('frequency', 1000.)`, and `lockin.frequency` is `lockin.get('frequency')`.  The assignment used to make a new attribute that the instrument knew nothing about.  Tab completion lists the properties.
- An instrument whose serial port goes away, because the cable was pulled, is closed and emits `lost(reason)`, as a camera does in QVideo.  One error is logged, and its widget or tree is disabled.
- `state()` returns the values of all of the properties, or `state(names)` of those that are named, read-only ones included, as in QVideo.  `settings` still has only those that can be set.
- A property may have a `unit`, which the tree shows, and `choices`, its valid values: a list, or a dict that gives the code for each label.  The tree shows the choices as a drop-down, and `get()` and `set()` use the code as before.  `codes()` labels codes that count from 0.  The instruments have them, so the time constant of an SR830 is `10 ms` in the tree and no longer `6`.

### Changed

- Every control widget is laid out anew, by the rules in `CLAUDE.md`: one titled box, columns that line up, measured values as plain text, no two labels alike, and switches that show their state.  The PDUS210 has a row for each quantity.  A number that is typed is sent when it is complete, not after each digit.
- Assigning an unknown public attribute of an instrument (`lockin.frequncy = 1000.`) raises `AttributeError`.  An instrument that needs an attribute of its own is a subclass, whose constructor may add it; private names (`_name`) are free.
- An instrument that is closed is left alone, as a camera is in QVideo: `get()` returns `None`, and `set()` and `execute()` log one warning.  They used to try, which logged a warning for each command, raised an error in some instruments, and announced a value that was never sent.
- Assigning `settings` uses `set()` for each value, so that open windows follow, and an unknown name is logged.
- `getValue(query, bool)` reads `0` and `1`; `'0'` was `True`.
- `QPDUS210.state()`, which reads the status block of the amplifier, is now `status()`, as for the IPG laser, to make room for the `state()` of every instrument.
- `QAbstractInstrument.properties` is a dictionary that gives a `PropertySpec` (type, range, setter and so on) for each name, as in QVideo, and no longer a list of names.  Iterating and `name in properties` work as before; use `list(instrument.properties)` for a list.  `propertyMeta()` is unchanged.
- `QAbstractInstrument.set()` reads the property back, and `propertyValue` (and `QInstrumentWidget.propertyChanged`) carries the value that the instrument has, not the value that was asked for.  This costs one query for each `set()`; a property whose getter measures something else than its setter sets is registered with `readback=False` (`power`, `current` and `emission` of `QOpus`).
- `set()` and `execute()` return at once when the instrument lives in a worker thread and the caller does not; `get()` and `settings` wait for the answer.  `flush()` waits until every request is done.  Nothing changes for an instrument in the main thread, as in a script.

### Fixed

- The DS345 widget has the whole range of the instrument: an amplitude up to 10 Vpp and a negative offset.
- In the PDUS210 widget, the power setting is beside the load power, which the power tracking controls; a frequency or voltage that the tracking sets cannot be typed.
- `QInstrumentRack` scrolls when its instruments are taller than its window, and its × buttons are not cut off.
- In the PDUS210 widget, the Enable button did nothing, the temperature was always 0, temperature and impedance were under the headings of frequency and voltage, and the frequency was overwritten while it was typed.
- **`qinstrument --fake` crashed when it showed a Proscan or a PDUS210.**
- **Opening the widget of a laser changed its setting**: an Opus1064 was set to 2 W, and an IPG laser to the current that it had just reported.  `valueChanged` of `QRotaryEncoderSpinBox` was the signal of the spinbox in it, and was not blocked with the signals of the widget.
- `amplitude_modulation()` of the DS345 sent its samples high byte first, and the instrument expects the low byte first.  It also went on when the instrument was not ready.  Samples beyond the full amplitude are limited; they used to change sign.
- A poll could take the answers to a command that has several exchanges: `stage()`, `focus()` and `description()` of the Proscan, `timers()` of the Opus lasers, `status()` of the IPG lasers, the uploads to a DS345 and the waveforms of a TDS1000.
- **A program that has an instrument widget or tree in a window of its own crashed when it ended**, or when that window was deleted.  The settings are saved when the program quits.
- Settings that could not be saved, because the disk was full for example, destroyed the ones that were saved before.
- A laser that does not answer held up the window.  The IPG and Opus lasers are polled in their own thread, from the first time that the widget is shown, and emit `polled`.
- The dial of a laser did not have the limit (`maximum_current`, `maximum_power`) that was saved.
- `qinstrument` no longer shows "QSocketNotifier::Exception is not supported on iOS" on macOS when an instrument is added.  Qt writes it for every serial port, and it is harmless.
- The pages of the core classes in the documentation were empty.  The guides are corrected, and their examples are tested.
- The amplitude of a DS345 lost its last digits (`0.50VP` read as 0), and was wrong if the display showed Vrms or dBm.
- The buttons of a `.ui` file that are named for a method of the instrument did nothing.
- A DS345 or Proscan that does not answer raised `ValueError` when its settings were read.  `report()` of the SR830 and SR844 and `position()` of the Proscan return `None` then, `status()` of the PDUS210 is empty, and `moving` has no value, where it was `False`.  A widget keeps its last value.
- A PDUS210 that does not answer froze the window for 7 s in each poll.  It is polled in its own thread, and `status()` no longer reads the port from another one.
- `qinstrument --fake` looked for hardware when it restored the last rack.
- The close button of the second of two instruments of the same kind removed the first.
- `from QInstrument.instruments import *` raised `AttributeError`.
- The tests replaced the settings in `~/.QInstrument` of the person who ran them.
- **"Use Saved" could switch a laser on**: `emission` of the IPG and Opus lasers and `enabled` of the PDUS210 are no longer part of `settings`, and are ignored in a file that has them.  Use `set()`.  An instrument names such properties in `_VOLATILE`.
- **Closing a rack, or removing an instrument from it, ended the program** ("QThread: Destroyed while thread is still running"), and the settings of the instruments were not saved.
- `QInstrument[pyqt5]` no longer installs PyQt5 5.15.12, which crashes when the program starts.
- A tree that was closed after its instrument replaced the saved settings with empty values.  `settings` leaves out what cannot be read, and is empty for an instrument that is closed.
- **One late reply shifted every reading that followed**: each query got the answer to the one before.  Input that nobody has read is discarded before each command.
- The replies of the PDUS210 to a new setting were not read, and could be taken for the answer to the next query.
- **A laser that stopped answering, because it was switched off or its cable came loose, ended the program** (IPG), or showed a current and temperatures of 0 (Opus).  Its properties have no value now, and the widget logs one warning and keeps the last values.
- The emission buttons of the lasers switch emission off if they cannot tell whether it is on.
- A switch of a DS345, SR830, SR844 or PDUS210 that did not answer read as `False`.  It has no value now, and is left out of `settings`.
- Documentation of `low_pass_slope` of the SR844 (0 is no filter) and of the powers of the PDUS210 (mW, not W), and two labels in the widget of the SR844.
- Trees show 1000 Hz and not 1e+03 Hz.
- Widgets and trees wrote to the instrument in the interface thread, so the window froze until the instrument answered.
- The interface thread and the worker thread could use the serial port at the same time and mix up their replies, for example when the Proscan stage was moved while its position was polled.  Each exchange now runs in the thread of the instrument.
- Controls showed the value that was asked for when the instrument had rounded or limited it.

## [3.1.0] — 2026-11-23

### Added

- `pyright` now checks the whole package, not only `lib/`.  The children that `uic.loadUi` attaches to the instrument widgets are declared by modules generated from the `.ui` files (`<name>_ui.py`; regenerate with `python -m QInstrument.lib.uitypes`), and `tests/test_uitypes.py` fails when one is stale.  `QSerialInstrument.receive` is overloaded on `raw`, and `find()` returns the type of the instrument it is called on.
- `QOpus`: `wavelength` and `minimum_power` are read-only properties taken from the class attributes `WAVELENGTH` and `MINIMUM_POWER`; the model subclasses (`Opus532`, `Opus660`, `Opus1064`) set them.  `power` and `maximum_power` carry the minimum and maximum as metadata.
- Quality gates: `ruff`, `pyright` (clean on `lib/`), a coverage floor, a Python 3.10 to 3.14 and PyQt5/PyQt6/PySide6 CI matrix, a wheel check, pre-commit hooks and Dependabot.
- Tests of the package list, the first import of each package and the conventions of `CLAUDE.md`, a suite that takes every instrument (fake, widget, tree, package) through the path of a user, and tests of `QJoystick`, `QJoystickPad` and `QRotaryEncoder`.
- `tests/test_docstrings.py`: every public class, function, method and property is documented (Sphinx lists only what has a docstring), and a `Parameters` section matches the signature.  Docstrings added to the `example()` functions and to `QLedWidget.blink`, `interval` and `sizeHint`.
- `tests/test_QTDS1000.py`; `TDS1000` is no longer exempt from the convention, docstring and package checks.
- `CONTRIBUTING.md`.

### Changed

- `QOpus`: power is clamped to `[MINIMUM_POWER, maximum_power]`, and `maximum_power` rejects values that are not positive or are outside `[MINIMUM_POWER, MAXIMUM_POWER]`.  `QOpusWidget` takes its device class from `INSTRUMENT` and applies `minimum_power` to the power encoder.
- The changelog is Markdown (`CHANGELOG.md`).  The publish workflow makes the GitHub release only after the package is on PyPI.
- `.githooks/pre-push` is replaced by `pre-commit` (`pre-commit install`).

### Fixed

- `QTDS1000.data()`: it called `get_value` (the method is `getValue`), took `int(data[1])` of a `bytes` (an ordinal, not a digit), and read the waveform up to the first newline, so a sample equal to 10 truncated it.  It now reads the IEEE 488.2 block by its declared length, converts the samples with `numpy`, and raises `ValueError` or `TimeoutError` instead of returning garbage.  `portname` is now `portName`, as in every other instrument.
- `QSerialInterface.readn()` discarded the bytes that arrived beyond the count that it was asked for, so a binary response could not be read in pieces.  It keeps them for the next call (they are dropped when the next command is transmitted).  `QSerialInstrument.readn()` is new.
- `QInstrumentWidget`: a debounce timer could fire after the widget was closed and write to a device whose widget was gone (a segfault in the suite under coverage).  Pending debounced changes are dropped on close.
- `QJoystick`: the dead-band `tolerance` was passed to `numpy.allclose` as `rtol`, so near the center (where the last value is 0) it suppressed nothing.  It is now an absolute tolerance, as documented.
- `QJoystickPad`: the knob returned to center after a click by a bare `QTimer.singleShot`, which raised `RuntimeError: wrapped C/C++ object has been deleted` if the pad was closed within 200 ms.  The timer is now a child of the pad.
- The rack picker listed `Opus`, the abstract base class, next to the real models.  Its shared widget is now `Opus/_widget.py`, which the picker does not see; the models import it from there.

### Removed

- Support for Python 3.10: `requires-python` is `>=3.11`, as in QVideo and QHOT.
- `QOpus.wavelength` is no longer writable.

## [3.0.2] — 2026-04-29

### Fixed

- `lib/QInstrumentWidget`, `lib/QInstrumentTree`: `_firstShow()` now calls `_syncProperties()` *before* `_startDeviceThread()`. Previously the sync ran after the device was moved to its worker thread; because `_syncProperties()` uses direct Python method calls (not Qt queued slots), the serial I/O executed on the main thread while the `QSerialPort` was owned by the worker thread. This triggered Qt's "QSocketNotifier: cannot be enabled from another thread" warning, caused `waitForReadyRead()` to fail, and left every property getter returning `None` — producing errors such as "Could not set harmonic to None" and locking the UI. Running the sync on the main thread (before the move) eliminates the cross-thread access entirely.

## [3.0.1] — 2026-04-29

### Fixed

- `lib/QInstrumentWidget`, `lib/QInstrumentTree`: removed automatic `startPolling()` call from `_firstShow()`. Auto-polling caused a race condition when SR830/SR844 instruments were embedded in scan-driven applications that also called `report()` from the main thread. Callers that need continuous updates must now invoke `startPolling()` explicitly (via `QMetaObject.invokeMethod(device, 'startPolling', QueuedConnection)` so it executes on the worker thread).

### Changed

- `instruments/StanfordResearch/SR830`, `instruments/StanfordResearch/SR844`: removed `x`, `y`, `r`, and `theta` from the property registry and dropped `QPollingMixin` from the class hierarchy. Both instruments are now pure control panels (sensitivity, time constant, frequency, etc.), consistent with their widgets and trees. The `report()` method remains as the measurement API for embedding applications. SR844 additionally drops `reference_frequency` and `if_frequency`.
- `instruments/PriorScientific/Proscan`: `QProscan` now inherits `QPollingMixin` and implements `_poll()` — each cycle queries `position()` and `active_limits()`, emitting `positionChanged` and a new `limitsChanged` signal. `POLL_INTERVAL` defaults to 200 ms. `QProscanWidget` drops its main-thread `QTimer` and cross-thread direct calls; it now connects to the device signals and starts polling via `invokeMethod(QueuedConnection)` in `_firstShow()`, keeping all serial I/O on the worker thread.
- `lib/QPollingMixin`: updated docstring to reflect that `startPolling()` must be called explicitly; it is no longer started automatically by `QInstrumentWidget` or `QInstrumentTree`.

## [3.0.0] — 2026-04-29

### Changed

- `lib/QSerialInterface.py`: non-blocking mode removed entirely. The `blocking` property, `dataReady` signal, `_buffer`, and `_handleReadyRead` slot have been deleted. `receive()` and `readn()` use `waitForReadyRead()` directly and are intended to run in a dedicated worker thread rather than on the GUI thread. The `QEventLoop`-based approach introduced in 2.4.0 has been reverted; `waitForReadyRead()` is safe in a worker thread and avoids reentrancy hazards.
- `lib/QSerialInstrument.py`: `QSerialInterface` is now constructed as a Qt child of the instrument (`parent=self`), so it migrates automatically when the instrument is moved to a worker thread.
- `lib/QInstrumentWidget.py`: on first show, the device is moved to a dedicated `QThread` so serial I/O no longer competes with the GUI event loop. Property sync is now fire-and-forget (`device.get()`); values are delivered asynchronously via the `propertyValue` signal to a new `_onPropertyValue` slot that applies them with signals blocked. `closeEvent` stops the thread before saving settings.
- `lib/QInstrumentTree.py`: full parity with `QInstrumentWidget` — same first-show threading lifecycle, `_restoreSettings()` with `QReconcileDialog`, and `closeEvent` save. `HARDWARE_DOMINANT` class attribute added.
- `lib/Configure.py`: `save()` accepts an optional `settings` parameter to avoid cross-thread reads when the device lives in a worker thread.
- `lib/lazy.py`: `values_differ()` extracted from `QInstrumentWidget` (was duplicated) and exported in `__all__`. `find_fake_cls()` added to `__all__`.
- `lib/QAbstractInstrument.py`: `handshake()`, `expect()`, and `getValue()` moved to `QSerialInstrument`. `QAbstractInstrument` now has no concept of hardware communication; it models only instrument state (property and method registry). A future transport subclass (e.g. `QGPIBInstrument`) would provide the same communication helpers over a different physical layer.
- `lib/QAbstractInstrument.py`: `persist` metadata flag removed from `settings` getter and setter. The base class now treats all writable properties as persistent. Instruments that need to exclude specific properties from save/restore should override `settings` in the instrument subclass (see `QProscan`).
- `instruments/PriorScientific/Proscan/instrument.py`: `speed` and `zspeed` are excluded from save/restore via a `settings` override and a `_VOLATILE` class attribute, replacing the former `persist=False` argument to `registerProperty()`.
- `lib/QInstrumentWidget.py`: `_firstShow()` now invokes `startPolling` via a queued `QMetaObject.invokeMethod` call after moving the device to its worker thread, if the device inherits `QPollingMixin`. `closeEvent()` calls `stopPolling()` before stopping the thread when the device supports it.
- `lib/QInstrumentTree.py`: same polling integration as `QInstrumentWidget`.
- `instruments/StanfordResearch/SR830/instrument.py`: `QSR830` now inherits `QPollingMixin` and overrides `_poll()` to use the `SNAP?9,3,4` batch command, emitting `frequency`, `r`, and `theta` as `propertyValue` signals on every tick.
- `instruments/StanfordResearch/SR844/instrument.py`: same as SR830.

### Added

- `lib/QPollingMixin.py`: new mixin class that adds a self-scheduling poll loop to any instrument. `startPolling()` begins the loop; `stopPolling()` ends it (safe to call from any thread). The loop uses `QTimer.singleShot` so the next query starts only after the current one completes, preventing query backup under any load. `POLL_INTERVAL` (default `0`) sets the delay between the end of one response and the start of the next. The default `_poll()` calls `get()` for every registered property; instruments that can batch multiple properties into a single query should override it.

### Removed

- `lib/QInstrumentWorker.py`: `QInstrumentWorker` removed. Use `QPollingMixin` on the instrument class instead.
- `instruments/StanfordResearch/SR830/worker.py`: `QSR830Worker` removed. Polling is now handled by `QSR830._poll()`.
- `instruments/StanfordResearch/SR844/worker.py`: `QSR844Worker` removed. Polling is now handled by `QSR844._poll()`.

## [2.4.1]

### Fixed

- `lib/QSerialInterface.py`: `receive()` now decodes bytes with `errors='replace'` instead of the strict default. Prevents a `UnicodeDecodeError` when `find()` scans a port occupied by an instrument that responds to `*IDN?` with non-UTF-8 bytes.

## [2.4.0]

### Changed

- `lib/QSerialInterface.py`: `receive()` and `readn()` switched from `waitForReadyRead()` to a scoped `QEventLoop` driven by `readyRead` and a `QTimer`. (This approach was reverted in the following release; see *Unreleased* above.)

### Deprecated

- `lib/QInstrumentWorker.py`: `QInstrumentWorker` is deprecated and will be removed in a future release.

## [2.3.2]

### Fixed

- `lib/QInstrumentWidget.py`: `showEvent` now defers first-show reconciliation via `QTimer.singleShot(0, ...)` instead of calling `_restoreSettings()` synchronously. Opening a `QReconcileDialog` (nested `exec()` event loop) from inside Qt's show-event sequence caused a segfault on all platforms; the deferred call runs after the show sequence completes, eliminating the re-entrancy.

## [2.3.1]

### Fixed

- `lib/lazy.py`: new `make_getattr(lazy, package)` factory replaces the hand-written `__getattr__` boilerplate in every instrument `__init__.py`. The resolved value is cached back into the package `__dict__` via `sys.modules[package].__dict__`, preventing Python's import machinery from shadowing it with the submodule object on subsequent accesses. All eleven leaf instrument packages updated to use the factory.

## [2.3.0]

### Added

- `instruments/__init__.py`: dynamic `__getattr__` aggregates all instrument classes from subpackages via `pkgutil.walk_packages`. Instrument classes can now be imported directly from `QInstrument.instruments` (e.g. `from QInstrument.instruments import QDS345Widget, QFakeSR830`) without specifying the full subpackage path. Adding a new instrument requires no changes to `instruments/__init__.py`.

## [2.2.0]

### Added

- `QAbstractInstrument.registerProperty` accepts a `persist` keyword (default `True`). Properties with `persist=False` are excluded from `settings` and never written to or restored from configuration files. `Proscan`: `speed` and `zspeed` set to `persist=False`.
- `Configure.read()` reads the saved JSON without applying it, enabling comparison before commit.
- `QInstrumentWidget._restoreSettings()`: on first show, hardware state is compared against the saved configuration. If no file exists the hardware state is saved; if values match nothing happens; if they differ a `QReconcileDialog` is shown so the user can choose which values to adopt. `HARDWARE_DOMINANT = True` on `QProscanWidget` makes "Keep Hardware" the default button.
- `QInstrumentWorker`: runs an instrument in a dedicated `QThread` with a zero-interval poll loop. `QSR830Worker` and `QSR844Worker` emit `[frequency, R, theta]` via `SNAP?9,3,4`.
- Opus laser: `STATUS?` property returns `True` (ENABLED) or `False` (DISABLED); logs a `WARNING` when `DISABLED` is received.
- Opus laser: `CONTROL=POWER` sent in `identify()` to establish power-control mode on every connection.

### Fixed

- `QLedWidget` rewritten to use `QPainter` instead of `QSvgRenderer`. Eliminates the `QtSvg` dependency and fixes a silent packaging bug where `QLedWidget.svg` was never included in the distributed wheel, causing `FileNotFoundError` on construction for PyPI installs.
- Opus laser: `POWER=`, `CURRENT=`, `ON`, and `OFF` setters now call `handshake()` instead of `transmit()`, consuming the acknowledgement response and preventing read desynchronisation.
- `QInstrumentWidget.set()`: replaced `blockSignals(True/False)` pair with `QSignalBlocker` so signals are correctly restored even if the setter raises.

## [2.1.0]

### Added

- `QInstrumentRack` now supports drag-to-reorder instrument slots. A `⋮` drag handle appears on each slot; dragging highlights the target with a colored bar and commits the move on release.
- `QInstrumentRack` close button (`×`) overlaid on each slot.
- `QInstrumentRack.editable` property (default `True`) hides or shows the toolbar, drag handles, and close buttons as a unit. Set `editable=False` for embedded rack contexts where the instrument set should be fixed.
- `-f` / `--fake` command-line flag for the `qinstrument` CLI and `QInstrumentRack.example()`: loads all instruments in fake (simulated) mode without probing hardware. The flag is remembered by the rack, so instruments added interactively via the picker dialog also use fake devices.
- `QLedWidget`: disabled widgets now render as `WHITE/OFF` (grayed out) regardless of their current color. Re-enabling restores the original color and state.
- Tests: `QInstrumentRack`, `QLedWidget`, and `QRotaryEncoderSpinBox` now have pytest coverage.

### Fixed

- Opus widget: poll timer is no longer started when the device port is not open, preventing spurious "Cannot send data: device is not open" log messages at startup.
- Opus widget: `maximum_power` is now initialized from the model subclass constant (`MAXIMUM_POWER`) rather than a hard-coded default.

## [2.0.0]

### Added

- Instruments are now organized in a two-level manufacturer hierarchy: `instruments/<Manufacturer>/<Name>/`. The instrument picker in `QInstrumentRack` discovers all packages that contain a `widget.py` at this depth.
- Novanta Opus family: `Opus` base class plus `Opus532`, `Opus660`, and `Opus1064` model subclasses. Each subclass sets `WAVELENGTH`, `MINIMUM_POWER`, and `MAXIMUM_POWER` as class attributes — no code duplication.
- `QInstrumentRack`: "Add instrument…" toolbar button that opens a picker dialog listing all discovered instrument widgets.
- `QInstrumentRack`: right-click context menu on each instrument slot to remove it at runtime.

### Changed

- All existing instrument packages moved to their manufacturer subdirectory. Import paths change from `QInstrument.instruments.<Name>` to `QInstrument.instruments.<Manufacturer>.<Name>`.

## [1.3.0]

### Added

- `QInstrumentTree`: a `pyqtgraph` `ParameterTree`-based inspector that presents all registered properties and methods for any instrument without requiring a `.ui` file. Properties are editable live; methods appear as buttons. Read-only properties are displayed but cannot be edited.
- `tree.py` module added to each instrument package (`QDS345Tree`, `QSR830Tree`, `QOpusTree`, etc.).
- `[tree]` optional dependency (`pip install 'QInstrument[tree]'`) pulls in `pyqtgraph>=0.13`.
- `QInstrumentTree.fields` / `FIELDS`: restrict the parameter tree to a named subset of properties and methods.

## [1.2.0]

### Added

- `registerProperty` accepts a `debounce` keyword (milliseconds). `QInstrumentWidget` coalesces rapid UI changes and sends only the final value to the device after the user pauses. Designed for controls (e.g. laser power) that must not receive a rapid stream of intermediate values.
- `QJoystick`: `padColor` and `knobColor` style properties, `setRange()` method, and several paint-event improvements.

### Changed

- IPGLaser widget overhauled: LED fault indicator, aiming-beam toggle, emission toggle, and improved status polling.

## [1.1.0]

### Added

- `QInstrumentRack`: top-level widget that holds multiple `QInstrumentWidget` instances in a vertical layout.
- `qinstrument` CLI entry point (also invokable as `python -m QInstrument`). With no arguments it restores the last session; with instrument names it loads those instruments.
- Instrument list is persisted to `~/.QInstrument/QInstrumentRack.json` on close and restored on next launch.

## [1.0.2]

### Fixed

- `QSerialInterface`: corrected PyQt6 compatibility — integer enum values are now accessed via the long-form scoped path (`BaudRate.Baud9600`, etc.) throughout.

## [1.0.1]

### Added

- GitHub Actions CI workflow: runs the full test suite on push/PR.

## [1.0.0]

### Added

- PiezoDrive PDUS210 ultrasonic amplifier: fully migrated to the `registerProperty()` API with fake device and widget.
- `Configure`: JSON-based save/restore gated on the `_shown` flag so test widgets closed during teardown do not write config files.
- Expanded pytest suite covering `QSerialInterface` and `QInstrumentWidget` auto-binding.

## [0.4.0]

### Added

- `pyproject.toml`-based packaging; installable from PyPI as `pip install QInstrument`.
- Initial Sphinx documentation published to Read the Docs.
- `pytest` test suite.
- `LICENSE.md` (GPLv3).
