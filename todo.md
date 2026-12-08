# Arduino Micro bring-up: debugging & hardware testing

Work through these in order — each step narrows down where the fault is.

## 0. Before flashing

- [ ] Install/update the **FreeRTOS** library (feilipu) from the Library Manager. Older
      versions may not enable USB on the 32U4, so the board's USB port never appears.
- [ ] Select **Tools → Board → Arduino Micro**.
- [ ] Compile and check the RAM report. The Micro has only 2.5 KB. If it's tight, lower
      `TXBUF_SZ` (e.g. 128) or `TASK_STACK_SZ` in `config.h`.
- [ ] Confirm the plotter's rear address switches match `PLOTTER_ADDR` (now **2**; the
      7470A ships set to 5).
- [ ] If sending through an external USB-serial/RS232 adapter on pins 0/1 instead of the
      Micro's own USB port, change `Serial` → `Serial1` in `plotadapter.ino`.

## 1. USB / firmware sanity

- [ ] After upload, run `ls /dev/cu.usbmodem*` — the port should appear **and stay**.
      If it disappears after a few seconds, the firmware is crashing (stack/RAM) or the
      FreeRTOS library is too old.
- [ ] Watch the LED (pin 13):
  - **3 short blinks + pause, repeating** → our `fatal_error()`: out of RAM at startup.
    Reduce `TXBUF_SZ` / `TASK_STACK_SZ`.
  - **Other fast steady blinking** → possibly the FreeRTOS library's own
    stack-overflow/out-of-memory error. Raise `TASK_STACK_SZ` if RAM allows.

## 2. Serial side, without the plotter

Talks only to the Micro's buffer, so this works with the GPIB cable unplugged:

```python
import serial, time
s = serial.Serial('/dev/cu.usbmodemXXXX', 9600, timeout=2)
time.sleep(2)
s.write(b'\x1b.L'); print(s.read_until(b'\r'))  # expect b'256\r' (TXBUF_SZ)
s.write(b'\x1b.B'); print(s.read_until(b'\r'))  # expect free space, e.g. b'256\r'
```

- [ ] `ESC . L` answers with `TXBUF_SZ`.
- [ ] `ESC . B` answers with the free buffer space.
- [ ] No reply → the problem is firmware/USB, not GPIB. Go back to step 1.

## 3. Wiring continuity

- [ ] Flash a throwaway sketch that pulls each GPIB pin low one at a time, 1 s each.
      Check each with a multimeter at the GPIB connector against the pin map in `config.h`
      to catch swapped or open wires.
- [ ] Confirm **ground**: GPIB pins 18–24 connected to Micro GND.

## 4. Bus line levels with the plotter connected

With the plotadapter firmware loaded and idle (lines released):

- [ ] Measure NRFD, NDAC and DAV with the plotter **off**: about 5 V (Micro pull-ups).
- [ ] Measure again with the plotter **on**: they should drop to about 3–3.5 V (the
      plotter's bus resistors) or be held low by the plotter.
- [ ] No change when the plotter powers on → cable/connector isn't making contact.

## 5. Activity LED during a transfer

Send some HPGL (see step 7) and watch the LED, which is on while each GPIB byte is being
handed over:

- [ ] **Stuck on** → waiting on the plotter's handshake lines (NRFD/NDAC). Suspect the
      address, wiring, or ground.
- [ ] **Brief flicker, then stuck, repeating every ~30 s** → GPIB timeout (`GPIB_TIMEOUT`)
      followed by a bus reset.
- [ ] **Flickering steadily while plotting** → data is flowing.

## 6. Logic analyzer (definitive)

Use a cheap 8-channel analyzer with PulseView, which has an IEEE-488 decoder.

- [ ] Probe ATN, DAV, NRFD, NDAC and DIO1–4 (all 8 DIO lines if channels allow).
- [ ] Remember GPIB is active-low: a low line = 1.
- [ ] Expected at the start of a transfer, with ATN low:
      `0x5F` (untalk), `0x3F` (unlisten), `0x40` (Micro talks, address 0),
      `0x22` (plotter listens, address 2).
- [ ] Then the HPGL bytes with ATN high.
- [ ] DAV goes low but NDAC never goes high → the plotter isn't accepting bytes. Most
      likely a wrong address (check the switches vs `PLOTTER_ADDR`).

## 7. End-to-end tests

- [ ] Draw test: send `IN;SP1;PA1000,1000;PD;PA3000,3000;PU;SP0;` — the plotter should
      draw a diagonal line.
- [ ] Two-way test: send `OI;` — the plotter should reply with its model (e.g. `7470A`).
- [ ] Long plot: send a large HPGL file and check nothing is dropped or garbled. This tests
      the new USB flow control; the sender shouldn't need XON/XOFF.

## Optional

- [ ] Uncomment `HANDSHAKE_DEBUG` in `config.h` (now compiles). `ESC . P` then prints the
      current handshake configuration.
