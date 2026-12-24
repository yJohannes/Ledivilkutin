# Ledivilkutin

**A fluid you can tilt, running on a microcontroller with 512 bytes of RAM.**

A hand-soldered 16×16 matrix of amber LEDs, an accelerometer and an ATmega8515L. Tilt it and 72 particles slosh around like liquid.

<!-- TODO: add a video or GIF of the real device -->

<p align="center">
  <img src="docs/simulation.gif" width="400" alt="Simulated fluid sloshing around a 16×16 grid of amber LEDs as gravity rotates">
  <br>
  <em>The device's simulation code running on a PC, rendered with <a href="docs/simulation_gif">docs/simulation_gif</a></em>
</p>

*Ledivilkutin* is Finnish for "LED blinker".

| | |
|---|---|
| **MCU** | ATmega8515L at 8 MHz, 8 KB flash, 512 B SRAM |
| **Display** | 16×16 amber LEDs, 4 brightness levels, driven directly from the I/O pins |
| **Sensor** | MPU6050 (GY-521) over a hand-written I2C driver |
| **Simulation** | 72 particles, Verlet integration, 20 steps per second |
| **Code** | C, integers only, with inline assembly in the LED interrupt |

## How it works

### The fluid

Every particle has a current and a previous position. Each step does the following:

1. **Move.** Verlet integration: the velocity is the current position minus the previous one.
2. **Push apart.** All 2,556 particle pairs are checked, and overlapping ones are separated along one axis.
3. **Pull together.** Every 3rd step, each particle moves one unit towards the center of mass. This is what makes it look like a liquid and not like sand.
4. **Slow down.** Every 5th step, friction takes one unit off the velocity.

### The display

Uses PWM, only one LED is ever on at a time due to current limits. Brightness is time based. A dim LED stays on for 50 µs, a medium one for 85 µs and a bright one for 185 µs. Values are calculated in [`docs/led_pwm.ipynb`](docs/led_pwm.ipynb)

A particle lights its own LED fully and adds one brightness level to each of its four neighbors, which gives the fluid soft edges.

### The device

```mermaid
stateDiagram-v2
    [*] --> Standby
    Standby --> Connecting: button
    Connecting --> Running: sensor found
    Running --> Connecting: sensor lost
    Connecting --> Standby: button
    Running --> Standby: button
```

In standby, both the microcontroller and the sensor sleep. If the sensor is missing, the corner LED blinks until it's back.

## Making it fit

At 8 MHz and 20 steps per second, there are 400,000 clock cycles for each step. The simulation takes roughly 240,000 of them (measured on an ATmega16), and the LED interrupt gets most of what's left. RAM is even tighter:

| SRAM | Bytes |
|---|---:|
| Particles, current and previous positions | 288 |
| Pin lookup tables | 96 |
| Brightness buffer | 64 |
| Everything else | 26 |
| **Left for the stack** | **38** |
| **Total** | **512** |

These are the tricks that made it possible.

### Simulation

- **One byte per coordinate.** The board is 256×256 units, so a position fits in a `uint8_t` and its top four bits are the LED it lights up. No scaling needed.
- **Velocity is free.** Verlet integration doesn't store it, and two's complement makes `(int8_t)(x - previous_x)` correct even when the subtraction wraps around.
- **Overflow is the wall.** `__builtin_add_overflow` detects a move that would leave the board, and the move is then skipped. Everything stays in 8 bits, and there is no separate boundary code.
- **Square particles.** Overlap is tested separately on each axis, so there are no multiplications or square roots, only 8-bit subtractions and comparisons.
- **Each pair once.** Particle `i` is only checked against `i + 1` and up, and both particles are pushed at the same time. This halves the work.
- **Halving without losing units.** One particle moves `overlap >> 1` and the other gets the rest, so an odd overlap is still fully resolved.
- **No spatial grid.** It would have reduced the pair checks, but it cost 139 bytes. Brute force won.
- **Not everything runs every step.** Gravity and the center of mass run every 3rd step and friction every 5th. Gravity and the center of mass are also offset, so they never land on the same step. Applying gravity less often made the simulation more stable, too.
- **Countdowns, not modulo.** `if (--timer == 0)` replaces `frame % 3`, which would need a slow software division.
- **Only comparisons for attraction and friction.** Both move things by exactly one unit, so they only need to know the direction, not the distance.
- **Pointers and locals.** The per-particle loops walk through the arrays with pointers and reuse values already in registers.

### LEDs

- **Two bits per LED.** The brightness of all 256 LEDs fits in 64 bytes.
- **Dark LEDs are skipped.** Four LEDs share a byte, so a zero byte skips four at once. A frame takes only as long as the lit LEDs need.
- **The timer changes for every LED.** Each brightness level has its own timer value, so four levels need one interrupt per lit LED instead of several passes over the matrix.
- **The LED index wraps by itself.** There are exactly 256 LEDs, so a `uint8_t` goes from 255 back to 0 without a check.
- **Whole ports at once.** Lookup tables hold ready-made values for the ports. Writing the next LED also turns the previous one off, so nothing has to be cleared first.
- **One pointer, three ports.** The tables for different ports are 16 bytes apart, so the assembly reads all of them from one pointer with a fixed offset.
- **Tables in RAM, not flash.** This costs 96 precious bytes, but a RAM read takes 2 cycles and a flash read takes 3, and this code runs thousands of times per second.
- **No variable shifts.** AVR can only shift one bit at a time, so `x << n` becomes a loop. The bit masks come from small tables, and shifting by four becomes a single `swap`.
- **Inline assembly for the port writes.** Together, the LED optimizations saved 50–80 cycles per interrupt.

### Sensor and timing

- **Only the bytes that matter.** The driver reads three bytes from the sensor: X high, X low (skipped over) and Y high. Only the top four bits of each axis are used, so the low bytes don't matter.
- **The sensor is only read when gravity is applied,** so every 3rd step.
- **The Z axis and the gyroscope are switched off** in the sensor.
- **Late steps aren't lost.** The step timer counts pending steps instead of setting a flag, so the simulation catches up after a slow step. This fixed very unstable frame times.
- **Sleep between steps.** If a step finishes early, the CPU idles until the next interrupt.
- **`-O2`, not `-Os`.** About 6% faster simulation for some 450 bytes of flash, and there was plenty of flash.

### Tried and dropped

- **A grid-based fluid** using a Margolus cellular automaton. Particles avoided the corner in opposite direction.
- **Round particles** using the approximation `max + min / 2` for distance.
- **Double buffering the LEDs.** The code is still there behind `LEDS_DOUBLE_BUFFER`, but it needs another 64 bytes, and there are only 38 left.

## The 3 AM bug

With 75 particles, three of them got stuck on `y = 0` and could only slide sideways. With 72, everything worked.

Reading the accelerometer needs about 37 bytes of it. With 75 particles only 26 are free, so the stack grows into the end of the particle arrays and overwrites the last particles. Dropping three particles frees 12 bytes, which is just enough.

## The circuit board mistake

There are no pins to spare for a button. It has to wake the chip from deep sleep, which only the external interrupt pins can do, and the LED matrix uses all of them. So the button shares PD2 with an LED column. Between steps, the firmware turns the LEDs off, makes PD2 an input for 10 µs, reads the button and switches it back.

The original circuit board designer made a mistake: the button connected PD2 **directly to GND**. A column pin is driven HIGH whenever its LEDs are off, which is almost always, so pressing the button while the device was running would have shorted a HIGH output straight to ground.

The fix was to cut the trace and solder a resistor in between. With 1 kΩ, a press draws at most 4.5 mA instead of shorting the pin. It still reads as a clear LOW: against the chip's internal 20 kΩ pull-up, the pin sits at about 0.21 V, well below the 0.9 V limit.

## Repository

| Folder | Contents |
|---|---|
| [`atmega8515`](atmega8515/README.md) | The firmware: LEDs, button, sensor, timing |
| [`c`](c/README.md) | The simulation, the I2C and MPU6050 drivers, and a GUI for tuning the parameters live |
| [`python`](python/README.md) | The first prototypes, including the abandoned grid version |
| [`arduino`](arduino/README.md) | Sends live accelerometer data to the PC simulations |
| [`notes`](notes) | Math and measurements: LED timing, pin current, cycle counts |
| [`docs`](docs) | The animation above and the code that renders it |

## Project timeline

| Date | Log |
|---|---|
| 16/11/2026 | Project is finished. |
|  | Sometime during this 12-day blur I made the box and put everything together |
| 4/11/2026 | I'm going to sleep now |
| 3/11/2026 | • Derived functions to calculate frequencies and `OCR0` values for LED interrupt timer.<br>• LED PWM should now work.<br>• Fixed TONS of bugs.<br>• Prepared to program the MCU tomorrow. |
| 2/11/2026 | • Struggled a lot with efficient LED PWM. Still finished it with hopefully enough optimizations. Lots of assumptions, some quite aggressive, were made and I hope the performance doesn't sway.<br>• Finished the microcontroller code. |
| 1/11/2026 | • Made good progress with the microcontroller code.<br>• Wrote the main loop<br>• Added button interrupt |
| 30/10/2026 - 31/10/2026 | • Prepare code for programming the microcontroller.<br>• Performance tests and optimization. |
| 29/10/2026 | • Finished porting the simulation.<br>• Achieved excellent stability and efficiency by using `__builtin_add_overflow` to not perform addition if overflow occurs. |
| 28/10/2026 | Began working on a GUI using Dear ImGui to tweak parameters during runtime. |
| 27/10/2026 | Simulation code almost fully ported. |
| 26/10/2026 | Began porting the simulation to C. |
| 25/10/2026 | • Awesome new ideas and improvements to the fluid simulation.<br>• Big: update position every frame but apply acceleration every 2nd. By far the most stable the simulation has been.<br>• Calculate center of mass every 3rd frame and pull particles towards it. Works surprisingly well.<br>• Removed spatial grid to free up 139 B. The naive approach paired with pair only comparison (`i: [0, pcount), j: [i+1, pcount]`) should be fine here.<br>• Put Z-accelerometer also in standby as it's not used. |
| 24/10/2026 | • Finished writing the I2C implementation for AVR and wrote MPU6050 headers.<br>• Organized project files. |
| 23/10/2026 | Got the I2C driver working and reading acceleration values from the MPU6050 GY-521. Massive. |
| 22/10/2026 | • Made the simulation use verlet integration for stability. Big upgrade.<br>• Began working on the I2C driver again. |
| 20/10/2026 | Worked on particle separation and simulation stability. |
| 19/10/2026 | • Started working on a particle based fluid simulation for more fluid-like behaviour.<br>• Wrote a spatial grid for efficient queries and force calculations for neighbouring particles. |
| 15/10/2026 | Soldered 127 LEDs, programming pins, button and battery leads. |
| 14/10/2026 | Soldered 60 LEDs |
| 1/10/2026 - 13/10/2026 | Worked on a grid based fluid simulation using CA Margolus algorithm. |
| 30/9/2026 | • Soldered the MCU, LEDs, resistors and a capacitor.<br>• Obtained the MPU6050 GY-521 for reading acceleration. |
| 29/9/2026 | Bought 220 LEDs. |
| pre | Started working on a grid based fluid simulation in Python. |

## License

[MIT](LICENSE)
