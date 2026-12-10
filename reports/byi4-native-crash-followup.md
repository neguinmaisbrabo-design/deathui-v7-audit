# BYI4 native crash follow-up (2026-12-09)

Evidence: tester camera-crash-logs-full.zip, native inventory run [48435763530](https://github.com/neguinmaisbrabo-design/deathui-v7-audit/actions/runs/48435763530). All inventory files passed SHA256SUMS.

## LocalTM
The captured vendor LocalTM core, wrapper, libOpenCL, libSGPUOpenCL and libdrm_sgpu match stock BYI4 byte-for-byte. Do not replace these with the same blobs.
Tombstones 11, 12, 13, 14 and 16 have the same fault offset (SGPUOpenCL 0x35a7120), clBuildProgram+348, LocalTM core 0x703ec. Instruction at 0x35a7120 is ldrb w8,[x19,#0xaa]. In tombstone 11 x19+0xaa equals the fault address. Android reports possible buffer overflow after secondary allocation; root cause and object layout not proven. Do not disable pointer tagging or patch the load blindly.
Ten embedded OpenCL source strings were independently extracted from the exact stock LocalTM core (hash f3f9c1969f0483e916e70d9fcb5e4a1075dbcef436858873956f098cb8deacd0). Compile-only probe: first trivial kernel, then each source in a separate process. Actual LocalTM options and camera namespace may differ, so a pass or normal compile rejection is inconclusive. No kernel dispatch.

## ENN
Tombstone 15: libgraphgen NNCExport::findNNCInput, uncaught runtime_error at nnc_export.cpp:208, NNC input size 4 vs meta input size 6. This is NOT the same failure as LocalTM. At 15:37:07.774 PID 23752 is started as com.samsung.android.app.smartcapture:ondemandscreenshotworker. At 15:37:08.571 it creates a TFLite NNAPI delegate; at 15:37:08.697 replaces 11 of 144 nodes with delegate nodes, yielding 7 partitions. ENN starts prepareModel at 15:37:08.700 and aborts at 15:37:08.765. Strong temporal association, not an independently proven binder caller. Compare stock SmartCapture APK, model and delegate options. Do not disable NPU globally or bypass the graph validation.

## Bluetooth
Tombstones 23 and 31: Bluetooth 1.1 HAL SIGABRT, free() from VendorInterface::vendor_sighandler, pointer tag truncated. Observed with stock-named and Thanatos kernels. Both process uptime 0s; could be a secondary cleanup failure. Establish the original signal/initialization problem before treating this as the cause of silent A2DP. Test offload on/off separately. No global pointer-tagging change.

## Status
Read-only analysis; no ROM images, firmware, SELinux, vendor, boot or thermal policies changed. Need stock system or stock component captures for MFHDR and SmartCapture compatibility. The native inventory did not cover system-side libraries. Hardware validation pending.
