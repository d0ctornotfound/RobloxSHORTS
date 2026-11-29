# Round 8 independent native-artifact review (pre-publication)
Render run: 46217597724; source commit: 4844748ab46659cc8738a55f2c5ccd28fbe49b0b. All 26 render jobs succeeded, including sh30-2060/job 141205285715. No failed render chunks or render retries. The 26 original artifact ZIPs were downloaded, the encoded chunks independently decoded, and the actual per-frame native manifests analyzed. This is artifact-level evidence, **not** a verification of the final committed narrated pilot. No additional rendering occurred.

479 frames at 30 fps, 540×960; 15.9667s; 11 compositions, 10 actual internal cuts. Ten largest consecutive-frame pixel changes align with the ten intended boundaries. Seven internal boundaries are sentence onsets; three montage boundaries are provisional, not independently word-aligned. Mean composition length 1.4515s.

All 11 performer holds were 20–76 frames (0.6667–2.5333s), within 15–90 frames. Unexpected within-hold world-space displacement intervals: performer 0, listeners 0. Three pointed listener reactions, max one per composition; actual listener moving intervals 3. Camera transform and focal-length max delta 0. Configured and observed breathing amplitude 0. No background-state actor samples: background motion budget untested, not passed. Maximum native near-black 1.71875% (gate <=2%). Speaker face safe in all 11 compositions and external speaker face ray blocks max 0. MCU passes 0/10 non-wide compositions (gate minimum face height .24); listener face safe 2/11; well passes 112/479 frames (23.38%). Overall behaviour QC FAILED; all 11 compositions fail at least one gate.

| Shot / global frame interval (end exclusive) | Held frames | Angle | Speaker face height fraction | Listener safe | Well visible frames | Pointed reaction count |
|---|---:|---|---:|---|---:|---:|
| sh23 1609–1657 | 48 | geography_wide | .15000004 | false | 0/48 | 0 |
| sh24 1657–1677 | 20 | front_mcu | .21827388 | false | 0/20 | 0 |
| sh25 1677–1745 | 68 | over_shoulder | .21481526 | false | 68/68 | 1 |
| sh26 1745–1807 | 62 | front_mcu | .20810246 | true | 0/62 | 0 |
| sh27 1807–1883 | 76 | side_profile | .20481348 | true | 0/76 | 1 |
| sh28 1883–1934 | 51 | front_mcu | .21827388 | false | 0/51 | 0 |
| sh29 1934–1978 | 44 | over_shoulder | .21310532 | false | 44/44 | 1 |
| sh30 1978–2006 | 28 | front_mcu | .20810241 | false | 0/28 | 0 |
| sh30 2006–2033 | 27 | side_profile | .20481354 | false | 0/27 | 0 |
| sh30 2033–2060 | 27 | front_mcu | .20810246 | false | 0/27 | 0 |
| sh30 2060–2088 | 28 | front_mcu | .20810241 | false | 0/28 | 0 |

Independent temporary silent concatenation SHA256: 26ee75ad2bf201f7b0585feb117a8ecdd4a96fb4416f1bdeec0983dcfcd2f2b0 (not the final narrated interview.mp4). Artifact-review frame sheet SHA256: 0859509aabbd7f396acba49c1e0b35459625b105edeea7355dc5a1d43260ed1e. Locally calculated native-artifact QC JSON SHA256: a3716f17d946e5605407caa9f0197c3b6dcbc8575bcf253dd50e0d0d70cd5ce3. These are provenance of the separate artifact review, not claims that these files were committed.

Supervisor approval: NO. Retain held poses, face swaps, locked cameras and still listeners. Next correction should solve camera/blocking together: raise speaker face scale to at least .24 without clipping listener, stage closer/depth-offset two-shots and distinct angle compositions, preserve the actual well in each required shot, eliminate foreground pole in sh26, validate all frames before rendering; explicitly exercise background-state behaviour in a later authorized pilot. Do not lower the gates or reintroduce ambient motion. No correction render authorized in this follow-up.

Publication recovery run 46219982152 reached startup_failure with zero jobs, logs endpoint HTTP 404, failed-job rerun request HTTP 403. Retry publication-only run 46220542055, source commit 9dba57f0d50882747a6cd8f768ec7b435156626e, uses the existing artifacts. Exact-commit media verification remains pending at the time of writing this artifact review.
