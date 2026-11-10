#ifndef QNX_SHADOW_HW_H
#define QNX_SHADOW_HW_H

#include <stdint.h>
#include <string.h>
#include <sys/neutrino.h>
#include "qnx_test.h"

#ifdef __cplusplus
extern "C" {
#endif

/* -------------------------------------------------------------
 * 1. AUTOMOTIVE CAN BUS SHADOW CLONE
 * Simulates real-time CAN 2.0B / CAN-FD ECU telemetry inside QNX
 * ------------------------------------------------------------- */

#define QNX_CAN_ID_VEHICLE_SPEED   0x120
#define QNX_CAN_ID_STEERING_ANGLE  0x130
#define QNX_CAN_ID_BRAKE_PRESSURE  0x140
#define QNX_CAN_ID_EMERGENCY_STOP  0x001

typedef struct {
    uint32_t can_id;
    uint8_t  dlc;
    uint8_t  data[8];
    uint64_t timestamp_cycles;
} qnx_shadow_can_frame_t;

/* Generate a deterministic synthetic CAN frame */
static inline int qnx_shadow_can_poll(qnx_shadow_can_frame_t *frame, uint32_t step) {
    if (!frame) return -1;
    frame->timestamp_cycles = ClockCycles();

    switch (step % 3) {
        case 0:
            frame->can_id = QNX_CAN_ID_VEHICLE_SPEED;
            frame->dlc = 2;
            frame->data[0] = (uint8_t)((step * 2) & 0xFF); /* Speed LSB (km/h) */
            frame->data[1] = 0;
            break;
        case 1:
            frame->can_id = QNX_CAN_ID_STEERING_ANGLE;
            frame->dlc = 2;
            frame->data[0] = (uint8_t)((step * 5) & 0xFF); /* Steering angle degrees */
            frame->data[1] = 0;
            break;
        case 2:
            frame->can_id = QNX_CAN_ID_BRAKE_PRESSURE;
            frame->dlc = 1;
            frame->data[0] = (uint8_t)(step > 50 ? 80 : 0); /* 80% brake applied after step 50 */
            break;
    }
    return 0;
}

/* -------------------------------------------------------------
 * 2. ROBOTICS 6-AXIS IMU SHADOW CLONE
 * Simulates real-time Gyroscope & Accelerometer telemetry
 * ------------------------------------------------------------- */

typedef struct {
    float accel_x, accel_y, accel_z; /* m/s^2 */
    float gyro_x, gyro_y, gyro_z;    /* rad/s */
    uint64_t sample_cycles;
} qnx_shadow_imu_sample_t;

/* Generate a synthetic 6-DoF IMU sample */
static inline int qnx_shadow_imu_poll(qnx_shadow_imu_sample_t *imu, uint32_t step) {
    if (!imu) return -1;
    imu->sample_cycles = ClockCycles();
    imu->accel_x = 0.05f * (float)(step % 10);
    imu->accel_y = 0.02f * (float)(step % 5);
    imu->accel_z = 9.81f; /* Gravity */
    imu->gyro_x  = 0.001f * (float)(step % 8);
    imu->gyro_y  = 0.002f * (float)(step % 4);
    imu->gyro_z  = 0.005f * (float)(step % 6);
    return 0;
}

#ifdef __cplusplus
}
#endif

#endif /* QNX_SHADOW_HW_H */

