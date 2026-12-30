# SlowOS v0.2.4 • Source proposals only • HOLD

This independent history holds five original text diffs and one excerpt.
No changes have been applied. Do not merge this branch or treat the files
as a patch series. The integration branch is not a replay base. Some diffs
overlap in desktop, storage and application code. All results below are
historical reports about specific variants. No combined or device verdict.

SHA256SUMS covers the six artifacts and this guide. Below, fingerprints
are SHA-256 digests of the named historical manifests unless marked as
individual files. The underlying captures are not included. The MIDI and
PDF diffs include the version directory in their paths. The others use
paths relative to v0.2.4.

## Display and startup

[Display excerpt](proposals/display-confirmation.partial.patch) retains 22
of 28 file diffs. All six pi-test diffs were omitted together to exclude
the launcher and its workflow. No result is claimed for this excerpt.

- A, base.manifest `a8847683d6addd1968a9d9e325bc6db5fa7062d1ebee13f6f0f37a6848c21f4e`
- Full original patch, withheld `ba03dbc17a471243cf88b4529d9cf851006918b14b79cc9b0fd26bd578dcda98`
- Intermediate after the original display change `382347141dda8c5c03817201579141212ba89d43a3a62519639849c8b548ae99`
- Previously reviewed repair `feaa79b56564cf10244d0cfee1e415eaec287656857e7340dde81d99b563e841`
- Full historical result, final.manifest `c69661c0773717f8fe8079295c28601b20d3126721e2a7ee5da87c0699402e01`

The full A route, intermediate delta and prior confirmation delta were
alternatives. Full replay passed in both directions. The historical suite
reported 11 startup methods passing. The excerpt cannot recreate that
result or supply the next proposal's base.

[Fail-closed follow-up](proposals/fail-closed.patch) requires exactly the
full final.manifest above. Its candidate.manifest is
`533ac4a52803eade1964be77361413f327c0d505e4b29c821d9750abd25159df`.
All 14 mock methods passed. Of 73 comparisons, 70 stayed identical.
Two attempted overlap cases were blocked. One genuinely exited launcher
also lost fallback because no PID had been observed. Separate starts,
restart and broad stop remain unresolved. No ownership guarantee.

## File preservation

[Provisional repair](proposals/preservation.patch) uses the baseline route.
The other two inputs require their own alternative deltas.

- Baseline `aeda354ba02f21a62bfcad426c9355d026d626028e6d94dd9ec1ebe9d8818c5e`
- Older repaired input `d0a4f965c65962cfdabf8e3e0092772d946319bb51101552d35166f4c560139d`
- Earlier candidate `25add744e0326a2e848da93bb94bd41dfa4a20d57c732b60220f631730757fcf`
- Provisional final.sha256 `4e695e7773e083d50c0170cf1242a601883fc9511373ee8a505f00cd5dfb20e8`

The earlier candidate failed seven extra assertions per mask. Focused
deletion, recovery and nine isolated comparisons supported the provisional
repair under 022 and 077. Exclude invalid mixed-cache controls. Broader
checks, stale records, late writes, rollback and durability remain open.

## slowWrite

[Writer proposal](proposals/write.patch) uses the audit route. Each other
input has a separate alternative. These are canonical tree JSON hashes.

- Audit `a683811cbe2ba30876c2b3edda6cfbbda4f3eb936e426234e8422e932d637d05`
- Reviewed `4a6f63784a183c04e5873f9779ee5b16b782fd9347c1a74db7a73969c569bbd5`
- Candidate `c27453a76741413127aa90d2cafc7f3ca27e31b020971e6494e91038b0b3b999`
- Repaired `3216b2c74ffecb2de80ce989d3e5ad1ca968319675762e5d1345784d31b98b4d`

Historical repair checks reported 129 per mask including diagnostics.
Independent source review remains on hold. Runner preflight was source
only and the runner was never executed. Native quit, input composition,
recovery and power-loss behavior remain unverified.

## slowMIDI

[Timing proposal](proposals/midi-timing.patch) uses original A. B and C
are alternative starting points for different deltas.

- A base.sha256 `3d3e099d9513b5fd0c1e1376a62ec3b0ad3caeef499ad902f94f95d3ad528666`
- A app.rs `c2f31046024e2e29fa7128ab1988d394d2531f048c3a7ad9a83fe18099a97165`
- B app.rs after the prior repair `338aa127a3b5d5d1eea23a4dc2909323f8f044cba0c2e91723c2af21aca13663`
- C app.rs after the six-finding candidate `8ddad6ef2391ece3cad18cbf4c45eb7f1603d0ddf4253a5562de541deeec1202`
- Timing source.sha256 `4a60003acba60aceb07efd1f2ad4261d191bb81091432d348327c7726cd4de5b`

Historical patch replay passed. The later paired run reported both builds
and both partial-loop controls passed. Temporary directory permission
denial stopped the unchanged writer before assertions. Repaired writer
and timing regressions did not run. No timing or native validation.

## PDF buffer

[PDF proposal](proposals/pdf.patch) is independent of the picker proposal.
The captured 236-file inventory governs, even where it differs from the
reference commit f79b5d5bb1419e2e6ec05232adb266f0a026f70f.

- Baseline `5dd134982460b04a760dad4eabab26822ca3737044ad0262ec9aa3d2fc306abf`
- Base slowview/src/app.rs `3890f9fb4578fea06344440746b5bc950e8a178d6f4f20ed2017a3719df2674d`
- Work manifest `127708611f9d21410d063629ed2743c684c48bf0d2582368f3859563e93e5e1b`

Candidate and controls unexecuted. No measured gains, isolation or
runtime verdict. The provisional picker baseline is excluded.
