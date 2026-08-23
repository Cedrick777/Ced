# Talking to the AULA F75's screen

Short version: **the F75's screen protocol is not publicly documented, and
nothing in this repo has been tested against real F75 hardware.** This file
records what is known, what is guessed, and how to check the difference on your
own keyboard before you let the program write to it.

## What is confirmed

| Fact | Source |
| --- | --- |
| AULA's screen keyboards (F75, F75 MAX, L99) enumerate as **`0c45:800a`** — a SONiX controller | community reverse-engineering of the L99 and F75 MAX |
| The screen only redraws after a **HID `SET_REPORT`** is sent to the keyboard device following the image transfer | same |
| GIF/image upload works **only in wired USB mode** — Bluetooth and 2.4GHz don't carry screen data | AULA's own instructions |
| AULA's frame header starts with the signature **`12 34 56 78`**, which matches no other ecosystem (not Turing Smart Screen's `ef 69`, not Ajazz/Mirabox) | L99 protocol notes |

## What is documented for the L99, and assumed here

The L99 is the F75's touchscreen sibling on the same silicon. Its image frame is
a 64-byte header followed by an ordinary JPEG:

```
Bytes 00-03   12 34 56 78     magic
Byte  04      02              command: push image
Bytes 05-07   00 00 00        padding
Bytes 08-11   height          uint32, little-endian
Bytes 12-15   width           uint32, little-endian
Bytes 16-55   00 x 40         padding
Bytes 56-59   02 00 00 00     constant, purpose unknown
Bytes 60-63   payload length  uint32, little-endian
Bytes 64-     JPEG            standard, unmodified (ff d8 ff e0 ...)
```

This is what `aula_pet.protocol.aula_header()` builds, and it is the default
framing in `device.json`.

Two things differ between the L99 and the F75, and both matter:

1. **Transport.** The L99 exposes its panel as a *serial* device (`eeef:268a`),
   separate from the keyboard. The F75 has no such second device reported, so
   its frames most likely go over HID to `0c45:800a` itself. That is why this
   program has both a `hid` and a `serial` backend, and why `probe` lists both.
2. **Resolution.** The L99 is a 3.98" 320x480 touchscreen. The F75's is a ~1.3"
   landscape TFT — its pixel dimensions are *not* published anywhere I could
   find. `240x135` is the default in `config.py` because it is the most common
   panel of that size, **not because it has been verified.**

## Observed on a real AULA F75 MAX

Captured with `python -m aula_pet probe` on Windows, product string
`AULA F75Max`, wired USB. All eight HID collections under `0c45:800a`:

| Interface | usage_page | usage | what it is |
| --- | --- | --- | --- |
| 0 | `0x0001` | `0x06` | keyboard |
| 1 | `0x000c` | `0x01` | consumer control (media keys) |
| 1 | `0x0001` | `0x80` | system control |
| 1 | `0x0001` | `0x06` | keyboard |
| 1 | `0x0001` | `0x02` | mouse |
| 1 | `0xffff` | `0x01` | vendor-defined |
| 2 | `0xff68` | `0x61` | **vendor-defined — screen candidate** |
| 3 | `0xff13` | `0x01` | **vendor-defined — screen candidate** |

Usage pages at `0xff00` and above are vendor-defined: whatever a keyboard does
that isn't keystrokes, media keys or mouse movement lives there. So the screen
traffic goes to **interface 2 (`0xff68`) or interface 3 (`0xff13`)** — the two
dedicated vendor interfaces — and the capture below only needs to say which,
and what the packets look like.

Note this is an **F75 MAX**. It shares `0c45:800a` with the plain F75, but the
two ship different vendor software, so don't assume the panel geometry or the
interface map carries across.

## Confirming it on your own keyboard

Nothing below needs code — it needs one capture.

1. **Find the interfaces.**

   ```bash
   python -m aula_pet probe
   ```

   Note the `interface`/`usage_page` of every `0c45:800a` entry. The screen
   almost certainly lives on the vendor-defined interface (usage page `0xff00`
   or similar), not on the one carrying keystrokes.

2. **Get the real resolution.** Upload any image with AULA's own software and
   look at what it produces — the software resizes to the panel's exact size,
   so the file it sends is the answer. Failing that, upload a GIF with a
   1-pixel border and see where it clips.

   ```bash
   python -m aula_pet config --set width=<real> --set height=<real>
   ```

3. **Capture a real upload.** With AULA's software on Windows, record the USB
   traffic while uploading an image:
   - install [Wireshark](https://www.wireshark.org/) with USBPcap,
   - capture on the USBPcap interface the keyboard is on,
   - filter with `usb.transfer_type == 0x02 || usb.transfer_type == 0x03`,
   - upload a small solid-colour image and stop the capture.

   On macOS or Linux, `usbmon` plus Wireshark does the same job.

4. **Read the capture against the table above.** Check, in order:
   - does the first packet start `12 34 56 78`?
   - are bytes 8-15 your panel's height and width?
   - is the payload a JPEG (`ff d8 ff`), or raw 16-bit pixels
     (`width * height * 2` bytes)?
   - how big is each write — 64 bytes? 65 with a leading report id?
   - what report is sent *after* the image? That's your refresh command.

5. **Write what you found into the config**, then let the program send:

   ```bash
   python -m aula_pet config \
       --set interface=1 \
       --set usage_page=0xff00 \
       --set pixel_format=jpeg \
       --set chunk_size=64 \
       --set report_id=0 \
       --set refresh='[0, 5, 1]' \
       --set backend=hid \
       --set confirmed=true
   ```

`confirmed` is the safety catch. The `hid` and `serial` backends refuse to send
a single byte while it is false, because writing invented reports at keyboard
firmware is how people end up with a keyboard that needs re-flashing.

## Until then

`python -m aula_pet gif` renders the pet at your panel's size and writes an
animated GIF. Upload that with AULA's own software and the pet is on the
keyboard today, on stock firmware, with no protocol work at all. Re-run it
whenever you want the screen to catch up with the pet's mood.

## Prior art worth reading

- [`Salamor/aula-l99-open-widgets`](https://github.com/Salamor/aula-l99-open-widgets)
  — where the L99 header layout above comes from.
- [`RoseWaveStudio/Aula-F75-Max-OSX`](https://github.com/RoseWaveStudio/Aula-F75-Max-OSX)
  — a macOS utility that does image/GIF upload to the F75 MAX; the closest
  existing implementation to what the `hid` backend is trying to do.
