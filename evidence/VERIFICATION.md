# Local verification before publication

The release was checked in a separate Linux/GCC 14.2.0 and CPython 3.12 environment:

- All four C++ correctness test programs compiled and passed.
- Two small Arabic/English fixture workloads passed the full position checks in the timing and ablation binaries.
- The Linux fixture fallback of the memory worker produced a valid match count/checksum; this is **not** the Windows memory measurement protocol.
- Archived evidence SHA-256 was verified.
- All 11 analytical tables reproduced numerically; all 7 paper tables were generated.
- All 5 regenerated plot PNGs matched the original plot SHA-256 hashes in this environment. Other platforms may differ in plot rendering but must preserve the numerical data.

Pending verification: clean full fresh remeasurement on Windows using the pinned data; actual public repository creation; and the first GitHub Actions run. This release does not assert that any of those pending steps have succeeded.
