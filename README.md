# ArchSweet 4.14.356 Kernel Builder (`sweet`)

Custom kernel builder for Xiaomi Redmi Note 10 Pro (`sweet`) running the 3-tier **Android / AI / Arch Linux ARM chroot** stack.
- Base: `sweet-organization/android_kernel_xiaomi_sm6150` (`4.14.356`, `sweet_defconfig`)
- Root: KernelSU-Next (`legacy` manual hooks, UAPI 5 aligned for Manager `v3.4.2`)
- Enabled Linux/Workstation features: `SYSVIPC`, `POSIX_MQUEUE`, `PID_NS`, `USER_NS`, `CRYPTO_ZSTD` + `ZRAM` zstd, `WIREGUARD`, `TCP BBR`.
