#include <stdio.h>
#include <unistd.h>
#include "qnx_test.h"
#include "qnx_shadow_hw.h"

/* Automotive Test: Process 50 synthetic CAN frames with real-time deadline */
static const char *test_automotive_can_loop(void) {
    qnx_shadow_can_frame_t frame;
    uint32_t speed_samples = 0;
    uint32_t emergency_brakes = 0;

    for (uint32_t i = 0; i < 60; i++) {
        int rc = qnx_shadow_can_poll(&frame, i);
        QNX_ASSERT(rc == 0, "Failed to poll shadow CAN frame");

        if (frame.can_id == QNX_CAN_ID_VEHICLE_SPEED) {
            speed_samples++;
        } else if (frame.can_id == QNX_CAN_ID_BRAKE_PRESSURE && frame.data[0] > 50) {
            emergency_brakes++;
        }
    }

    QNX_ASSERT(speed_samples == 20, "Incorrect number of speed CAN frames");
    QNX_ASSERT(emergency_brakes > 0, "Failed to detect shadow emergency brake event");
    return NULL; /* PASS */
}

/* Robotics Test: 6-Axis IMU Sensor Fusion Pipeline */
static const char *test_robotics_imu_fusion(void) {
    qnx_shadow_imu_sample_t sample;
    float cumulative_accel = 0.0f;

    for (uint32_t step = 0; step < 50; step++) {
        int rc = qnx_shadow_imu_poll(&sample, step);
        QNX_ASSERT(rc == 0, "Failed to poll shadow IMU sample");
        cumulative_accel += (sample.accel_x * sample.accel_x) + (sample.accel_y * sample.accel_y);
    }

    QNX_ASSERT(cumulative_accel > 0.0f, "IMU calculation failure");
    return NULL; /* PASS */
}

int main(void) {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    qnx_test_begin_report();

    /* Test 1: Automotive Shadow CAN Bus loop with 500us budget */
    QNX_RUN_TEST(&suite, test_automotive_can_loop, 500.0);

    /* Test 2: Robotics Shadow IMU loop with 500us budget */
    QNX_RUN_TEST(&suite, test_robotics_imu_fusion, 500.0);

    qnx_test_end_report(&suite);

    return (suite.failed == 0) ? 0 : 1;
}
