# Offline Pi output review

Both boards have an empty approval table. The build entry points refuse
operation and the overlay rejects writable USB export. This directory
contains no card writer, image builder or device launcher.

The tests use temporary directories, synthetic profiles and mocked tool
responses. They check policy files, MIDI paths, links, inventories and
boot payloads. Run them from this directory with Python 3 via
`python3 -B -m unittest -f test_midi_checks`.

An independent review would need to establish each board's final policy
files and tool identities before any profile could be considered. Never
derive approval from the outputs under review. Mock results cannot establish
boot behavior, mount safety, device ownership or persistence.
