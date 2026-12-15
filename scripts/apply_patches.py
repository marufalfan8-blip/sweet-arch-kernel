#!/usr/bin/env python3
"""Apply KernelSU-Next legacy manual hooks, path_umount backport, and ArchSweet 3-tier defconfig."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]).resolve()


def patch_once(rel_path: str, anchor: str, replacement: str, marker: str) -> None:
    p = ROOT / rel_path
    text = p.read_text(encoding="utf-8")
    if marker in text:
        print(f"[SKIP] {rel_path}: already contains {marker}")
        return
    if anchor not in text:
        raise RuntimeError(f"Anchor not found in {rel_path}:\n{anchor}")
    new_text = text.replace(anchor, replacement, 1)
    p.write_text(new_text, encoding="utf-8")
    print(f"[OK] Patched {rel_path}")


# 1. drivers/input/input.c
patch_once(
    "drivers/input/input.c",
    "\tint disposition = input_get_disposition(dev, type, code, &value);\n",
    "\tint disposition = input_get_disposition(dev, type, code, &value);\n\n"
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern bool ksu_input_hook __read_mostly;\n"
    "\textern int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value);\n"
    "\tif (unlikely(ksu_input_hook))\n"
    "\t\tksu_handle_input_handle_event(&type, &code, &value);\n"
    "#endif\n",
    "ksu_handle_input_handle_event",
)

# 2. fs/exec.c
patch_once(
    "fs/exec.c",
    "\tstruct files_struct *displaced;\n\tint retval;\n",
    "\tstruct files_struct *displaced;\n\tint retval;\n\n"
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern int ksu_handle_execveat(int *fd, struct filename **filename_ptr, void *argv,\n"
    "\t\t\t\t       void *envp, int *flags);\n"
    "\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);\n"
    "#endif\n",
    "ksu_handle_execveat",
)

# 3. fs/open.c (anchor specifically inside SYSCALL_DEFINE3(faccessat, ...))
patch_once(
    "fs/open.c",
    "\tunsigned int lookup_flags = LOOKUP_FOLLOW;\n\n\tif (mode & ~S_IRWXO)",
    "\tunsigned int lookup_flags = LOOKUP_FOLLOW;\n\n"
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern int ksu_handle_faccessat(int *dfd, const char __user **filename_user, int *mode,\n"
    "\t\t\t\t        int *flags);\n"
    "\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);\n"
    "#endif\n\n"
    "\tif (mode & ~S_IRWXO)",
    "ksu_handle_faccessat",
)

# 4. fs/read_write.c
patch_once(
    "fs/read_write.c",
    "\tif (!(file->f_mode & FMODE_CAN_READ))\n\t\treturn -EINVAL;\n",
    "\tif (!(file->f_mode & FMODE_CAN_READ))\n\t\treturn -EINVAL;\n\n"
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern bool ksu_vfs_read_hook __read_mostly;\n"
    "\textern int ksu_handle_vfs_read(struct file **file_ptr, char __user **buf_ptr,\n"
    "\t\t\t\t       size_t *count_ptr, loff_t **pos);\n"
    "\tif (unlikely(ksu_vfs_read_hook))\n"
    "\t\tksu_handle_vfs_read(&file, &buf, &count, &pos);\n"
    "#endif\n",
    "ksu_handle_vfs_read",
)

# 5. fs/stat.c
patch_once(
    "fs/stat.c",
    "\tunsigned int lookup_flags = LOOKUP_FOLLOW | LOOKUP_AUTOMOUNT;\n",
    "\tunsigned int lookup_flags = LOOKUP_FOLLOW | LOOKUP_AUTOMOUNT;\n\n"
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);\n"
    "\tksu_handle_stat(&dfd, &filename, &flags);\n"
    "#endif\n",
    "ksu_handle_stat",
)

# 6. kernel/reboot.c
patch_once(
    "kernel/reboot.c",
    "\t/* We only trust the superuser with rebooting the system. */\n",
    "#ifdef CONFIG_KSU_MANUAL_HOOK\n"
    "\textern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);\n"
    "\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n"
    "#endif\n\n"
    "\t/* We only trust the superuser with rebooting the system. */\n",
    "ksu_handle_sys_reboot",
)

# 7. Backport path_umount (fs/internal.h + fs/namespace.c)
patch_once(
    "fs/internal.h",
    "extern void __init mnt_init(void);\n",
    "extern void __init mnt_init(void);\nint path_umount(struct path *path, int flags);\n",
    "int path_umount(",
)

patch_once(
    "fs/namespace.c",
    "static bool is_mnt_ns_file(struct dentry *dentry)\n",
    "static int can_umount(const struct path *path, int flags)\n"
    "{\n"
    "\tstruct mount *mnt = real_mount(path->mnt);\n\n"
    "\tif (flags & ~(MNT_FORCE | MNT_DETACH | MNT_EXPIRE | UMOUNT_NOFOLLOW))\n"
    "\t\treturn -EINVAL;\n"
    "\tif (!may_mount())\n"
    "\t\treturn -EPERM;\n"
    "\tif (path->dentry != path->mnt->mnt_root)\n"
    "\t\treturn -EINVAL;\n"
    "\tif (!check_mnt(mnt))\n"
    "\t\treturn -EINVAL;\n"
    "\tif (mnt->mnt.mnt_flags & MNT_LOCKED)\n"
    "\t\treturn -EINVAL;\n"
    "\tif (flags & MNT_FORCE && !capable(CAP_SYS_ADMIN))\n"
    "\t\treturn -EPERM;\n"
    "\treturn 0;\n"
    "}\n\n"
    "int path_umount(struct path *path, int flags)\n"
    "{\n"
    "\tstruct mount *mnt = real_mount(path->mnt);\n"
    "\tint ret;\n\n"
    "\tret = can_umount(path, flags);\n"
    "\tif (!ret)\n"
    "\t\tret = do_umount(mnt, flags);\n"
    "\tdput(path->dentry);\n"
    "\tmntput_no_expire(mnt);\n"
    "\treturn ret;\n"
    "}\n"
    "EXPORT_SYMBOL(path_umount);\n\n"
    "static bool is_mnt_ns_file(struct dentry *dentry)\n",
    "int path_umount(",
)

# 8. Hook drivers/Kconfig & drivers/Makefile for KernelSU
kconfig = ROOT / "drivers/Kconfig"
kc_text = kconfig.read_text(encoding="utf-8")
if 'drivers/kernelsu/Kconfig' not in kc_text:
    idx = kc_text.rfind("endmenu")
    if idx == -1:
        raise RuntimeError("endmenu not found in drivers/Kconfig")
    kc_text = kc_text[:idx] + 'source "drivers/kernelsu/Kconfig"\n\n' + kc_text[idx:]
    kconfig.write_text(kc_text, encoding="utf-8")
    print("[OK] Patched drivers/Kconfig")

makefile = ROOT / "drivers/Makefile"
mk_text = makefile.read_text(encoding="utf-8")
if "kernelsu" not in mk_text:
    mk_text += "\nobj-$(CONFIG_KSU) += kernelsu/\n"
    makefile.write_text(mk_text, encoding="utf-8")
    print("[OK] Patched drivers/Makefile")

# 9. Update arch/arm64/configs/sweet_defconfig for ArchSweet 3-tier
defcfg = ROOT / "arch/arm64/configs/sweet_defconfig"
lines = defcfg.read_text(encoding="utf-8").splitlines()
overrides = {
    "CONFIG_LOCALVERSION": 'CONFIG_LOCALVERSION="-ArchSweet"',
    "CONFIG_SYSVIPC": "CONFIG_SYSVIPC=y",
    "CONFIG_POSIX_MQUEUE": "CONFIG_POSIX_MQUEUE=y",
    "CONFIG_PID_NS": "CONFIG_PID_NS=y",
    "CONFIG_USER_NS": "CONFIG_USER_NS=y",
    "CONFIG_CRYPTO_ZSTD": "CONFIG_CRYPTO_ZSTD=y",
    "CONFIG_ZRAM_DEF_COMP_LZ4": "# CONFIG_ZRAM_DEF_COMP_LZ4 is not set",
    "CONFIG_ZRAM_DEF_COMP_ZSTD": "CONFIG_ZRAM_DEF_COMP_ZSTD=y",
    "CONFIG_ZRAM_DEF_COMP": 'CONFIG_ZRAM_DEF_COMP="zstd"',
    "CONFIG_ZRAM_SIZE_OVERRIDE": "CONFIG_ZRAM_SIZE_OVERRIDE=4",
    "CONFIG_KSU": "CONFIG_KSU=y",
    "CONFIG_KSU_MANUAL_HOOK": "CONFIG_KSU_MANUAL_HOOK=y",
    # Box64 / Wine automatic binary execution
    "CONFIG_BINFMT_MISC": "CONFIG_BINFMT_MISC=y",
    # Full USB Serial / COM port OTG drivers
    "CONFIG_USB_ACM": "CONFIG_USB_ACM=y",
    "CONFIG_USB_SERIAL": "CONFIG_USB_SERIAL=y",
    "CONFIG_USB_SERIAL_GENERIC": "CONFIG_USB_SERIAL_GENERIC=y",
    "CONFIG_USB_SERIAL_CH341": "CONFIG_USB_SERIAL_CH341=y",
    "CONFIG_USB_SERIAL_CP210X": "CONFIG_USB_SERIAL_CP210X=y",
    "CONFIG_USB_SERIAL_FTDI_SIO": "CONFIG_USB_SERIAL_FTDI_SIO=y",
    "CONFIG_USB_SERIAL_PL2303": "CONFIG_USB_SERIAL_PL2303=y",
    "CONFIG_USB_SERIAL_OPTION": "CONFIG_USB_SERIAL_OPTION=y",
    # Kernel config audit (/proc/config.gz) & desktop HID / tmpfs extras
    "CONFIG_IKCONFIG": "CONFIG_IKCONFIG=y",
    "CONFIG_IKCONFIG_PROC": "CONFIG_IKCONFIG_PROC=y",
    "CONFIG_HIDRAW": "CONFIG_HIDRAW=y",
    "CONFIG_UHID": "CONFIG_UHID=y",
    "CONFIG_INPUT_UINPUT": "CONFIG_INPUT_UINPUT=y",
    "CONFIG_TMPFS_XATTR": "CONFIG_TMPFS_XATTR=y",
    "CONFIG_TMPFS_POSIX_ACL": "CONFIG_TMPFS_POSIX_ACL=y",
    # Docker / Podman native namespaces & cgroup controllers
    "CONFIG_IPC_NS": "CONFIG_IPC_NS=y",
    "CONFIG_MEMCG": "CONFIG_MEMCG=y",
    "CONFIG_MEMCG_SWAP": "CONFIG_MEMCG_SWAP=y",
    "CONFIG_MEMCG_SWAP_ENABLED": "CONFIG_MEMCG_SWAP_ENABLED=y",
    "CONFIG_CGROUP_PIDS": "CONFIG_CGROUP_PIDS=y",
    "CONFIG_CGROUP_DEVICE": "CONFIG_CGROUP_DEVICE=y",
    "CONFIG_CFS_BANDWIDTH": "CONFIG_CFS_BANDWIDTH=y",
    "CONFIG_NET_CLS_CGROUP": "CONFIG_NET_CLS_CGROUP=y",
    "CONFIG_CGROUP_NET_PRIO": "CONFIG_CGROUP_NET_PRIO=y",
    # Container networking, bridge NAT, IPv6 NAT, IPVS
    "CONFIG_BRIDGE_NETFILTER": "CONFIG_BRIDGE_NETFILTER=y",
    "CONFIG_NETFILTER_XT_MATCH_ADDRTYPE": "CONFIG_NETFILTER_XT_MATCH_ADDRTYPE=y",
    "CONFIG_NETFILTER_XT_MATCH_IPVS": "CONFIG_NETFILTER_XT_MATCH_IPVS=y",
    "CONFIG_MACVLAN": "CONFIG_MACVLAN=y",
    "CONFIG_IPVLAN": "CONFIG_IPVLAN=y",
    "CONFIG_VXLAN": "CONFIG_VXLAN=y",
    "CONFIG_IP_VS": "CONFIG_IP_VS=y",
    "CONFIG_IP_VS_PROTO_TCP": "CONFIG_IP_VS_PROTO_TCP=y",
    "CONFIG_IP_VS_PROTO_UDP": "CONFIG_IP_VS_PROTO_UDP=y",
    "CONFIG_IP_VS_RR": "CONFIG_IP_VS_RR=y",
    "CONFIG_IP_VS_NFCT": "CONFIG_IP_VS_NFCT=y",
    "CONFIG_NF_NAT_IPV6": "CONFIG_NF_NAT_IPV6=y",
    "CONFIG_IP6_NF_NAT": "CONFIG_IP6_NF_NAT=y",
    "CONFIG_IP6_NF_TARGET_MASQUERADE": "CONFIG_IP6_NF_TARGET_MASQUERADE=y",
    # OverlayFS full features + SquashFS (AppImage / Flatpak / Snap)
    "CONFIG_OVERLAY_FS_REDIRECT_DIR": "CONFIG_OVERLAY_FS_REDIRECT_DIR=y",
    "CONFIG_OVERLAY_FS_INDEX": "CONFIG_OVERLAY_FS_INDEX=y",
    "CONFIG_SQUASHFS": "CONFIG_SQUASHFS=y",
    "CONFIG_SQUASHFS_XATTR": "CONFIG_SQUASHFS_XATTR=y",
    "CONFIG_SQUASHFS_LZ4": "CONFIG_SQUASHFS_LZ4=y",
    "CONFIG_SQUASHFS_XZ": "CONFIG_SQUASHFS_XZ=y",
    "CONFIG_SQUASHFS_ZSTD": "CONFIG_SQUASHFS_ZSTD=y",
    # Memory deduplication, ZRAM writeback, CRIU inspection
    "CONFIG_KSM": "CONFIG_KSM=y",
    "CONFIG_ZRAM_WRITEBACK": "CONFIG_ZRAM_WRITEBACK=y",
    "CONFIG_CHECKPOINT_RESTORE": "CONFIG_CHECKPOINT_RESTORE=y",
}
seen = set()
out_lines = []
for line in lines:
    matched = None
    for key in overrides:
        if line.startswith(f"{key}=") or line == f"# {key} is not set":
            matched = key
            break
    if matched:
        if matched not in seen:
            out_lines.append(overrides[matched])
            seen.add(matched)
    else:
        out_lines.append(line)

for key, val in overrides.items():
    if key not in seen:
        out_lines.append(val)

defcfg.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
print("[OK] Updated arch/arm64/configs/sweet_defconfig")
