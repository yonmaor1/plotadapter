"""Send a tiny HPGL test, then watch the adapter's free buffer space for 40 s.

Usage: python gpib_probe.py /dev/cu.usbserial-XXXX

Reading the output:
  free space back to 256 within ~1 s   -> the plotter accepted every byte over GPIB
  stuck below 256 for ~30 s, then 256  -> GPIB handshake timed out (GPIB_TIMEOUT)
                                          and the adapter flushed its buffer
"""
import sys
import time

import serial

s = serial.Serial(sys.argv[1], 9600, timeout=2)
time.sleep(2.5)  # opening the port resets the Nano; wait for it to boot
s.reset_input_buffer()

s.write(b'\x1b.L')
print('ESC . L ->', s.read_until(b'\r'))

s.write(b'IN;SP1;SP0;')
t0 = time.monotonic()
while time.monotonic() - t0 < 40:
    s.reset_input_buffer()
    s.write(b'\x1b.B')
    print('%5.1fs  free=%s' % (time.monotonic() - t0,
                               s.read_until(b'\r').strip().decode()))
    time.sleep(1)
s.close()
