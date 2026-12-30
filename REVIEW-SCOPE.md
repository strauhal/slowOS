# SlowOS integration review

This branch is for source review. It does not authorize a device build,
writable export or a release.

## Included

- v0.2.2 retains the upstream Pi launch, focus and repaint paths. The desktop
  and Files use refreshed icons. Settings can locate installed icons. Folder
  launches record the opening position and the desktop waits for the last
  tracked instance before marking an app closed. Music selects the requested
  track on launch and desktop search recognizes M4A.
- v0.2.4 requests a centered, unmaximized initial window on macOS.
- The v0.2.4 overlay refuses writable USB export. The offline Pi output
  checks have no approved board profiles. The review subset omits the
  device writer, privileged launcher, media bundling and build workflow.
  Its synthetic tests cover the validator only. The desktop still has a
  connection menu and the export command returns failure.

## Held separately

| Work | Remaining decision |
|---|---|
| Alternate v0.2.2 Pi overlay and media bundle | Resolve competing launchers, panel settings, hardware driver variants and content policy before replacing upstream behavior. |
| Display, startup and supervisor | The historical display repair assumes another source tree. The single-invocation guard sacrifices fallback after an unobserved exit. The ownership model assumes containment and signaling that neither board has demonstrated. Supervisor execution remains on hold. |
| File preservation, Trash and Notes | Focused synthetic passes leave broader recovery, stale state and durability checks open. Exclude invalid shared-cache controls. |
| Writer and MIDI | The writer runner remains unexecuted. The paired MIDI builds and partial-loop controls succeeded, but a temporary-directory permission error preceded the original writer assertions. Repaired writer and timing cases did not run. |
| Picker and PDF | Source proposals only. No paired runtime, isolation or performance verdict. |
| USB recovery | Independent follow-up blocked. Keep writable export disabled. |

The checks here do not establish native application behavior, hardware
timing, physical storage durability, safe device operation or target
support for either Pi board. Resolve each hold independently before
bringing its changes into a release.
