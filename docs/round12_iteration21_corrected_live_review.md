# Round 12 — corrected iteration 21 attempt 2 live archive review

**Nonterminal checkpoint, not aggregate release gate or independent publication audit.** Corrected run 46306188908, retry plan 141552333148 succeeded. At this checkpoint 9/11 composition jobs complete technically, no infrastructure failures; sh25-1677 job 141554305165 and sh29-1934 job 141554305199 are still in the native preflight step. The superseded run 46302579113 is not authoritative. Corrected iteration 22 run 46330749439 plan job 141559748753 is already dependency-waiting; do not duplicate it.

Downloaded and independently read all nine completed corrected composition archives. All record renderer source 852d8ec6c4ecd8b5c7036be79246c2b0324e6c72. Local archive inventory: 765 files, 419454555 uncompressed bytes. SHA256 of sorted UTF-8 newline-terminated lines `key/path<TAB>byte_count<TAB>file_sha256`: 0a7b095bcc966aab7238085a309f3afaa24d8a4dbeaea7f2d774c6a3050d3b04. All 18 selected PNG hashes match selection manifests. This does not replace the complete terminal publication-tree audit.

| key | artifact ID | trials | fresh selection | local pass | well |
|---|---:|---:|---:|---|---|
| sh23-1609 | 15337663949 | 92 | null | no | no |
| sh24-1657 | 15338257464 | 99 | null | no | no |
| sh26-1745 | 15338016535 | 15 | 14 | yes | yes |
| sh27-1807 | 15336933509 | 1 | 0 | yes | yes |
| sh28-1883 | 15337269191 | 14 | 0 | yes | no |
| sh30-1978 | 15339710187 | 36 | 23 | yes | no |
| sh30-2006 | 15337463154 | 12 | 11 | yes | yes |
| sh30-2033 | 15337783407 | 12 | 0 | yes | no |
| sh30-2060 | 15338127351 | 100 | null | no | no |

Actual current subset: 6 passing local selections, 3 null, 2 pending; 3/6 required well-positive, 2/2 wides. No fallback. Visual inspection of selected frame sheet: sh26 and sh30B recognisable well but excessively high camera, weak expression legibility; sh27 recognisable well/readable far listener; sh28 and sh30C readable singles but not complete landmark; sh30A well partly readable but strict proxy fails and is not credited. No block visual approval.

- sh23: 43 physical precheck rejects, 49 focal rejects, zero native selections. Best focal trial 76 readable ratio .8969268159299761, horizontal union at min face lens 1.0535976661821391.
- sh24: 49 physical rejects, 48 focal rejects, 2 actual rendered candidates fail. Trial 0 has 3D facing .7617536256148014, paired focal ratio 1.0005654950521596, both face heights .18113289773464203/.18071472644805908, all-frame physical clear and landmark true. Actual 20-frame full-head union x=.016431650146842003–.9789371490478516, width .9625054989010096 (max .95); 11/20 frames fail head containment. Trial 2 additionally fails physical clearance. No fallback.
- sh30D: 46 physical rejects, 54 focal rejects, zero rendered candidates. Best focal trial 18 readable ratio .9249214515699993, min-face lens 285.0841929359499 vs max head-safe lens 263.6804855499805, width at minimum face lens 1.0217083822587514. None of these finite searches prove global infeasibility.

Preservation seeds verified in corrected run, not inferred from the superseded run: sh26 trial 14, sh27 trial 0, sh30B trial 11 all pass local and well gates with 3/3 selected PNG hashes verified. sh30A trial 23 passes local composition but well false. Iteration22 code requires fresh native results, not reuse. Other explicit required seed inputs remain iteration20 sh29 trial3 and sh25 trial1/2; the iteration22 plan asserts emission.

Independent configuration check against downloaded plan matrix artifact 15337546847: 26 chunks, 11 units, 479 frames. All 381 trial task definitions across the nine archives compared against matrix units; zero changes to actor dictionaries (including full action tracks), model, camera mode, drift, drift sign, calibration, angle, principal, cut cue/alignment, composition start/end or grade fill. Not encoded motion measurement. Iteration21 vs iteration22 assess()/gate() source text exactly identical (7703 chars).

Prior iteration20 independent audit records 1923 files and 1657104442 bytes, tree exact match; evidence commit 5f92495a586081cc98deb3bb6dca8879ddf32d9e. Iteration22 script commit 35710c0e4151ae44d1c4a8e89ab67fbd0775bdd3; workflow trigger 8b9d0f172b9819da59bd93071c35b2e1ab31787e. Its audit commit message incorrectly says iteration20 but actual run, paths, and audit args target corrected iteration21; no mutation of running workflow. Terminal audit must be checked by actual iteration/run fields, not message text.

Do not render pilot until aggregate strict pass and visual review. No gate changes, source/locked-chapter changes, full-film render, or deletions. 

### Corrected iteration 21 — drift-aware optical diagnosis

Shot 24 trial 0: initial readable focal feasibility 1.000565, full locked-pose/drift-aware ratio 0.992006 (<1.000). Native union head envelope 96.2505% (>95%), 11/20 unsafe frames. Shot 29 trial 10, corrected archive 15339383099: initial 1.017786, drift-aware 0.986701 (<1.000); native envelope 96.6416%, 14/44 unsafe frames and one external narrator face-ray obstruction. Full pose sequence and unchanged camera drift must enter the optical fit; both need a genuinely different static camera geometry or staging, not a zoom-out or simple recenter. These are candidate-specific bounds, not global infeasibility. The iteration22 prioritized seed commit 59364ab2240815bd12f3a7979c5c205ce9c625b1 explicitly includes shot29 trial10 alongside iteration20 trial3. Fresh native all-frame geometry/ray checks and existing strict gates remain mandatory. No pilot authorization.
