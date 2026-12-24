/**
 * @file capture.c
 * @brief Runs the device's simulation on a PC while gravity makes one full turn,
 *        and writes the LED brightness levels (0-3) to a file.
 *
 * Output: FRAMES frames of 16x16 bytes, one byte per LED.
 * Built and run by make_gif.py.
 */

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "sim.h"
#include "sim_config.h"

#define TWO_PI 6.283185307179586

// One full turn of gravity
#define FRAMES 200

#define ONE_G 64               // 1 g as the high byte of the sensor at +/-2 g
#define ACCELERATION_SHIFT 4   // Same as in sensor.c

static uint8_t leds[LED_COUNT];


static void add_brightness(int i)
{
    if (leds[i] < 3)
        ++leds[i];
}


// Same result as leds_add_particle() in leds.c, without the bit packing.
static void add_particle(uint8_t x, uint8_t y)
{
    int i = y * 16 + x;

    leds[i] = 3;
    if (x > 0)  add_brightness(i - 1);
    if (x < 15) add_brightness(i + 1);
    if (y > 0)  add_brightness(i - 16);
    if (y < 15) add_brightness(i + 16);
}


// Same timing as sensor_update_acceleration() in sensor.c.
static void update_acceleration(int frame)
{
    a.x = 0;
    a.y = 0;

    if (--sim_accel_timer == 0)
    {
        double angle = TWO_PI * frame / FRAMES;

        sim_accel_timer = SIM_ACCELERATION_INTERVAL;
        a.x = (int8_t)(ONE_G * sin(angle)) >> ACCELERATION_SHIFT;
        a.y = (int8_t)(ONE_G * cos(angle)) >> ACCELERATION_SHIFT;
    }
}


int main(int argc, char **argv)
{
    if (argc != 2)
    {
        fprintf(stderr, "Usage: capture <output file>\n");
        return 1;
    }

    FILE *out = fopen(argv[1], "wb");
    if (!out)
    {
        perror(argv[1]);
        return 1;
    }

    simulation_init();

    for (int frame = 0; frame < FRAMES; ++frame)
    {
        update_acceleration(frame);
        simulation_step();

        memset(leds, 0, sizeof(leds));
        for (int i = 0; i < SIM_PARTICLE_COUNT; ++i)
            add_particle(p[i].x >> 4, p[i].y >> 4);

        fwrite(leds, 1, sizeof(leds), out);
    }

    return fclose(out) == 0 ? 0 : 1;
}
