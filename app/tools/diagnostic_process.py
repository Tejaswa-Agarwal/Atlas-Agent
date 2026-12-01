"""Linux child process for two fixed diagnostics. Invoked via python -I -S."""
import ctypes
import os
import resource
import sys
import time


def run(operation):
    if operation not in ("uptime", "architecture"):
        return 2
    resource.setrlimit(resource.RLIMIT_CPU, (1, 1))
    resource.setrlimit(resource.RLIMIT_AS, (64 << 20, 64 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x80000000)  # SCMP_ACT_KILL_PROCESS
    if not ctx:
        return 1
    for name in (b"write", b"exit_group", b"exit", b"uname", b"clock_gettime"):
        syscall = lib.seccomp_syscall_resolve_name(name)
        if syscall < 0 or lib.seccomp_rule_add(ctx, 0x7fff0000, syscall, 0):
            return 1
    if lib.seccomp_load(ctx):
        return 1
    value = os.uname().machine if operation == "architecture" else str(int(time.clock_gettime(time.CLOCK_BOOTTIME)))
    os.write(1, value.encode("ascii"))
    os._exit(0)


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
