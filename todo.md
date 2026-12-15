# PlotAdapter bring-up: debugging & hardware testing

The current hardware is an **Arduino Nano**. Work through the general steps in order;
each one narrows down where the fault is. Do your board's section (Nano or Micro below)
alongside step 0, and use it wherever a general step says "see board section".

## General (both boards)

### 0. Before flashing

- [ ] Install/update the **FreeRTOS** library (feilipu) from the Library Manager.
- [ ] Select the board and do the "Before flashing" items in your board's section.
- [ ] Compile and check the RAM report ("Global variables use…"). If it's tight, lower
      `TXBUF_SZ` (e.g. 128) first, then `TASK_STACK_SZ`, in `config.h`.
- [ ] Confirm the plotter's rear address switches match `PLOTTER_ADDR` (now **2**; the
      7470A ships set to 5).

### 1. Firmware sanity

- [ ] Check the firmware is alive. How depends on the board; see board section.
- [ ] Watch the LED (pin 13):
  - **3 short blinks + pause, repeating** → our `fatal_error()`: out of RAM at startup.
    Reduce `TXBUF_SZ` / `TASK_STACK_SZ`.
  - **Other fast steady blinking** → possibly the FreeRTOS library's own
    stack-overflow/out-of-memory error. Raise `TASK_STACK_SZ` if RAM allows. (May not
    show on the Micro; see board section.)

### 2. Serial side, without the plotter

Talks only to the adapter's buffer, so this works with the GPIB cable unplugged. Use the
port name from your board's section:

```python
import serial, time
s = serial.Serial('/dev/cu.XXXX', 9600, timeout=2)
time.sleep(2)  # required on the Nano: opening the port resets it
s.write(b'\x1b.L'); print(s.read_until(b'\r'))  # expect b'256\r' (TXBUF_SZ)
s.write(b'\x1b.B'); print(s.read_until(b'\r'))  # expect free space, e.g. b'256\r'
```

- [ ] `ESC . L` answers with `TXBUF_SZ`.
- [ ] `ESC . B` answers with the free buffer space.
- [ ] No reply → the problem is firmware/USB/serial settings, not GPIB. Go back to step 1.

### 3. Wiring continuity

- [ ] Flash a throwaway sketch that pulls each GPIB pin low one at a time, 1 s each.
      Check each with a multimeter at the GPIB connector against the pin map in `config.h`
      to catch swapped or open wires.
- [ ] Confirm **ground**: GPIB pins 18–24 connected to Arduino GND.

### 4. Bus line levels with the plotter connected

With the plotadapter firmware loaded and idle (lines released):

- [ ] Measure NRFD, NDAC and DAV with the plotter **off**: about 5 V (Arduino pull-ups).
- [ ] Measure again with the plotter **on**: they should drop to about 3–3.5 V (the
      plotter's bus resistors) or be held low by the plotter.
- [ ] No change when the plotter powers on → cable/connector isn't making contact.

### 5. Activity LED during a transfer

Send some HPGL (see step 7) and watch the LED, which is on while each GPIB byte is being
handed over:

- [ ] **Stuck on** → waiting on the plotter's handshake lines (NRFD/NDAC). Suspect the
      address, wiring, or ground.
- [ ] **Brief flicker, then stuck, repeating every ~30 s** → GPIB timeout (`GPIB_TIMEOUT`)
      followed by a bus reset.
- [ ] **Flickering steadily while plotting** → data is flowing.

### 6. Logic analyzer (definitive)

Use a cheap 8-channel analyzer with PulseView, which has an IEEE-488 decoder.

- [ ] Probe ATN, DAV, NRFD, NDAC and DIO1–4 (all 8 DIO lines if channels allow).
- [ ] Remember GPIB is active-low: a low line = 1.
- [ ] Expected at the start of a transfer, with ATN low:
      `0x5F` (untalk), `0x3F` (unlisten), `0x40` (adapter talks, address 0),
      `0x22` (plotter listens, address 2).
- [ ] Then the HPGL bytes with ATN high.
- [ ] DAV goes low but NDAC never goes high → the plotter isn't accepting bytes. Most
      likely a wrong address (check the switches vs `PLOTTER_ADDR`).

### 7. End-to-end tests

- [ ] Draw test: send `IN;SP1;PA1000,1000;PD;PA3000,3000;PU;SP0;`. The plotter should
      draw a diagonal line.
- [ ] Two-way test: send `OI;`. The plotter should reply with its model (e.g. `7470A`).
- [ ] Long plot: send a large HPGL file and check nothing is dropped or garbled. What
      flow control the sender needs depends on the board; see board section.

### Optional

- [ ] Uncomment `HANDSHAKE_DEBUG` in `config.h`. `ESC . P` then prints the current
      handshake configuration. (Its strings are stored in flash via `F()`, so it costs
      little RAM.)

## Arduino Nano (ATmega328P): current hardware

### Before flashing

- [ ] Select **Tools → Board → Arduino Nano**. If upload fails with "not in sync", set
      **Processor → ATmega328P (Old Bootloader)** (common on clones).
- [ ] RAM is only **2 KB**, so the general step 0 RAM check matters most here. If you
      see the 3-blink pattern, try `TXBUF_SZ` 128 first.
- [ ] There is no `Serial1`. Pins 0/1 are shared with the on-board USB chip, so if you
      use an external RS232 adapter on them, unplug USB.
- [ ] If you enable `DTR_PIN`, keep it on **A0** (the `config.h` example; pin 4 would
      clash with `DIO3`). The only other free pin is 13 (the LED); A6/A7 are
      analog-input only.

### Host / sender requirements

- [ ] Easiest: use hpplot with `--nano` (branch `yon/nano-plotadapter` in `hpplot/`),
      e.g. `hpplot --nano /dev/cu.usbserial-XXXX plot.hpgl`. Its defaults (9600 baud,
      `query` flow control) plus `--nano` (waits for the reset and checks the adapter
      answers) cover everything below.
  - With the 10 µF RESET–GND capacitor fitted (see below), `--nano` becomes optional:
    the board no longer resets on open, so plain `hpplot` works. Still use it, or wait
    a few seconds, right after plugging in, since power-up still boots the board
    (clones with the old bootloader wait in it for 1–2 s).
- [ ] Port is `/dev/cu.usbserial-*` (FTDI) or `/dev/cu.wchusbserial*` (CH340). Older
      macOS versions may need a CH340 driver.
- [ ] Open the port at **9600 8N1**. The baud rate is real on the Nano.
- [ ] **Opening the port resets the Nano.** Wait ~2 s after opening before sending, or
      the first bytes (often `IN;`) are lost. Reopening the port mid-plot aborts the plot.
      Optional: a 10 µF capacitor between RESET and GND stops this; remove it to upload.
- [ ] **The sender must do flow control.** The USB chip doesn't hold the host off, and
      bytes beyond the 64-byte UART buffer are dropped. Use one of:
  - hpplot, which polls free space with `ESC . B`
  - ENQ/ACK, set up with `ESC . H` / `ESC . I`
  - XON/XOFF via `ESC . I`. Use a block size well above the default 80, because an
    FTDI chip can have up to 256 bytes in flight.

### Firmware-alive check (general step 1)

- [ ] The serial port stays present even if the firmware has crashed (it belongs to
      the USB chip), so "port disappears" tells you nothing. Use general step 2
      (`ESC . L` answers) as the alive check.
- [ ] The RX/TX LEDs blink with serial traffic, which helps with step 2.
- [ ] FreeRTOS's own error blink drives PB5, which is the pin-13 LED on the Nano, so
      the general step 1 "other fast blinking" check applies.

### End-to-end (general step 7)

- [ ] Long plot: send with one of the flow-control methods above and check nothing is
      dropped. A plain `cat file > /dev/cu…` **will** lose data on long plots.

## Arduino Micro (ATmega32U4)

### Before flashing

- [ ] Make sure the FreeRTOS library is up to date. Older versions may not enable USB on
      the 32U4, so the board's USB port never appears.
- [ ] Select **Tools → Board → Arduino Micro**.
- [ ] RAM is 2.5 KB.
- [ ] If sending through an external USB-serial/RS232 adapter on pins 0/1 instead of the
      Micro's own USB port, change `Serial` → `Serial1` in `plotadapter.ino`.

### Host / sender requirements

- [ ] Port is `/dev/cu.usbmodem*`. The baud rate is ignored (native USB).
- [ ] Flow control is automatic over USB: the firmware stops reading when the buffer is
      full and USB makes the host wait. No XON/XOFF needed.

### Firmware-alive check (general step 1)

- [ ] After upload, run `ls /dev/cu.usbmodem*`. The port should appear **and stay**.
      If it disappears after a few seconds, the firmware is crashing (stack/RAM) or the
      FreeRTOS library is too old.
- [ ] The FreeRTOS library's own error blink may drive PB5, which on the Micro is
      **D9 = NDAC**, not the LED (unverified). So the general step 1 "other fast blinking"
      may not be visible; a crash may show up as NDAC toggling instead.

### End-to-end (general step 7)

- [ ] Long plot: tests the USB back-pressure flow control. The sender shouldn't need
      XON/XOFF.
