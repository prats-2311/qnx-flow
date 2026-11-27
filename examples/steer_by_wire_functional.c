/*
 * Functional verification suite for both steer-by-wire torque lock implementations.
 * Verifies torque computation correctness without priority contention so both
 * mutex and semaphore strategies PASS functional checks.
 */

#include <pthread.h>
#include <semaphore.h>
#include <stdint.h>
#include "qnx_test.h"
#include "steer/torque_mutex.c"
#include "steer/torque_sem.c"

static const char *test_torque_mutex_version(void) {
    torque_state_t st = {0, 0, 0};
    int32_t torque = torque_mutex_apply(&st, 1200);
    QNX_ASSERT(torque == 2400, "unexpected mutex torque computation");
    QNX_ASSERT(st.steering_angle_mdeg == 1200, "steering angle mismatch");
    QNX_ASSERT(st.seq == 1u, "sequence counter mismatch");
    return NULL;
}

static const char *test_torque_semaphore_version(void) {
    torque_state_t st = {0, 0, 0};
    int32_t torque = torque_sem_apply(&st, 1200);
    QNX_ASSERT(torque == 2400, "unexpected semaphore torque computation");
    QNX_ASSERT(st.steering_angle_mdeg == 1200, "steering angle mismatch");
    QNX_ASSERT(st.seq == 1u, "sequence counter mismatch");
    return NULL;
}

int main(void) {
    pthread_mutex_init(&g_torque_mtx, NULL);
    sem_init(&g_torque_sem, 0, 1);

    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);
    qnx_test_begin_report();

    QNX_RUN_TEST(&suite, test_torque_mutex_version, 5000.0);
    QNX_RUN_TEST(&suite, test_torque_semaphore_version, 5000.0);

    qnx_test_end_report(&suite);

    pthread_mutex_destroy(&g_torque_mtx);
    sem_destroy(&g_torque_sem);
    return (suite.failed == 0) ? 0 : 1;
}
