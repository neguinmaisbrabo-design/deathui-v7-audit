# Stock BYI4 component verification

Source: owner-provided BYI4-components.tar.gz. All 105 manifest entries passed SHA-256. System and system_ext fingerprints identify samsung/a55xnsxx/essi:15/AP3A.240905.015.A2/A556EXXSABYI4:user/release-keys. APK and Bluetooth APEX ZIP CRC checks passed. These are local reference files, not published blobs.

## MFHDR
Stock floating_feature.xml declares mfhdr.arcsoft.v2.
Stock system/lib64/libhigh_dynamic_range.arcsoft.so SHA256 1633f03383dcc7c66961eb1da563258fb41a0a2fd819dc8a7fb08c84469786c0; SONAME matches. Exports ARC_HDR_Init, Process, PreProcess, Uninit, GetDefaultParam, GetVersion, SetReservedParam, SetCallback, ParameterDetect.
Both the stock APK and the previously supplied donor SamsungCamera.apk contain the MFHDR v2 class and token, and their libnode-jni.so strings reference the library and unversioned ARC_HDR entry points as well as V4-specific entry points. This supports a v2 test, not a v4 substitution. Their bundled libmpbase.so files are byte-identical (6187fbff994699aca4ec22b27aee4b31e758093862135abbe31c6f08d7cb0e0c) and export all six MMem symbols imported by the stock HDR library. Check actual linker namespace, loaded dependency path, public library access, function signatures and runtime buffer/structure layout. Do not globally replace floating features or other HDR nodes. Isolated candidate: stock HDR library plus exactly mfhdr.arcsoft.v2 in existing feature list, retaining donor tokens. Test separately from SDR change. No hardware success claim.

## LocalTM
Recovered system-side libLocalTM_pcc.camera.samsung.so (293569dc0ae0885d855b3ee69b17b5eae606c29d0a9abe8b838e4e32b4b62c54) and stock saiv/localtm calibration files. Map includes IMX906, S5KGN5, IMX258, IMX616. Timestamp file is empty in stock and tester, so it is not a meaningful discriminator. Compare actual donor system-side library and data, not just timestamp. Vendor-side OpenCL compiler/core already match stock. No blind GPU replacement.

## NPU
Recovered stock SmartCapture.apk including nopp_3dl_006_rtdetr_irb_r18vd_128hd_r6_d3_fsmall_768_v15.1_3class_st2_float16.tflite (8500324 bytes) and libSPenTFLite.so. DEX references setUseNNAPI and NNAPI delegate. Need donor SmartCapture APK to compare model tensors, partitioning, and delegate invocation. Stock libenn_wrapper_system.so requires libenn_sys_public_api_cpp.so, which was not selected by the extraction filter; do not deploy wrapper alone. Do not disable NNAPI globally.

## Bluetooth / Photo Editor
Recovered stock com.android.btservices.apex with apex_payload.img and apex_manifest.pb; also stock PhotoEditor_Full.apk and libarcsoft_photoeditor.arcsoft.so. Compare versions, exports, API contracts, model data and signatures before selecting changes. Stock Android 15 Bluetooth APEX is not an automatic replacement for Android 17 APEX. Keep trusted signatures and verification intact.
Stock SRIB CNN, HumanAware and OpenCV hashes match the three earlier pinned BYI4 inputs.

No ROM, vendor, GPU driver, APEX, SELinux or boot changes made. No proprietary stock blobs uploaded to the public fork. Hardware tests and donor component comparison remain pending.
