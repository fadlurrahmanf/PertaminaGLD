"""Prevent automatic sleep only while the GLD4 recording session is active."""
import ctypes
import sys

continuous = 0x80000000
system_required = 0x00000001
kernel32 = ctypes.windll.kernel32
previous = kernel32.SetThreadExecutionState(continuous | system_required)
if not previous:
    raise OSError('Unable to request system-awake state')
print('GLD4_SESSION2_AWAKE_REQUEST_ACTIVE', flush=True)
try:
    for line in sys.stdin:
        if line.strip().lower() == 'stop':
            break
finally:
    kernel32.SetThreadExecutionState(continuous)
    print('GLD4_SESSION2_AWAKE_REQUEST_RELEASED', flush=True)
