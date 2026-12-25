# QInstrument — Future Work

Ideas for upgrades and extensions, in no particular order.

## Coverage

The floor is 86% and the measured coverage 88% (2026-12-24); QVideo and QHOT
have a floor of 95%.  What is left is
mostly the instrument classes (`DS345`, `IPGLaser`, `Opus`, `Proscan`,
`SR830`, `SR844`: the methods that talk to the hardware, to be tested against
a scripted serial stand-in), `Proscan`'s widget and `QInstrumentRack`'s mouse
handling.  Raise `fail_under` in `pyproject.toml` as they get tests.
