/*
 * Steer-by-wire priority-inversion demo using untimed setup/teardown hooks.
 * A steering-control thread shares torque state with a low-priority diagnostics
 * logger while a medium-priority simulated CAN burst load runs on the same CPU.
 * A refactor swaps the pthread mutex for a semaphore "to simplify"; functional
 * tests still pass, yet the steering thread's lock wait grows because
 * semaphores have no owner and provide no priority inheritance.
 */

#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/neutrino.h>
#include "qnx_flow_agent.h"
#include "steer/torque_mutex.c"
#include "steer/torque_sem.c"

#define DEMO_PAIRS          40
#define DIAG_HOLD_ITERS     1000
#define SIM_CAN_BURST_ITERS 60000

static torque_state_t g_torque_state = {0, 0, 0};
static volatile uint32_t g_sink = 0;

static sem_t g_diag_go;
static sem_t g_diag_locked;
static sem_t g_diag_done;
static sem_t g_can_go;
static sem_t g_can_done;
static sem_t g_workers_ready;

static volatile sig_atomic_t g_demo_stop = 0;

static void diag_hold_cs(void) {
    volatile uint32_t x = g_torque_state.seq + 1u;
    for (int i = 0; i < DIAG_HOLD_ITERS; i++) {
        x = (x * 1664525u) + (uint32_t)i;
    }
    g_torque_state.seq = x;
    g_torque_state.steering_angle_mdeg = (int32_t)(x & 0xFFu);
    g_torque_state.torque_cmd_mnm = (int32_t)((x >> 8) & 0xFFu);
}

static void simulated_can_burst_work(void) {
    volatile uint32_t frame_acc = 0x55AAu;
    for (int i = 0; i < SIM_CAN_BURST_ITERS; i++) {
        frame_acc = (frame_acc * 1664525u) + (uint32_t)i;
    }
    g_sink = frame_acc;
}

/* Low-priority diagnostics logger acquires both lock primitives across its hold window */
static void *diag_logger_thread(void *arg) {
    (void)arg;
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1);
    sem_post(&g_workers_ready);

    while (1) {
        sem_wait(&g_diag_go);
        if (g_demo_stop) {
            break;
        }
        pthread_mutex_lock(&g_torque_mtx);
        sem_wait(&g_torque_sem);
        sem_post(&g_diag_locked);

        diag_hold_cs();

        sem_post(&g_torque_sem);
        pthread_mutex_unlock(&g_torque_mtx);
        sem_post(&g_diag_done);
    }
    return NULL;
}

/* Medium-priority simulated CAN burst worker always executes when released */
static void *simulated_can_burst_thread(void *arg) {
    (void)arg;
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1);
    sem_post(&g_workers_ready);

    while (1) {
        sem_wait(&g_can_go);
        if (g_demo_stop) {
            break;
        }
        simulated_can_burst_work();
        sem_post(&g_can_done);
    }
    return NULL;
}

/* Untimed setup: ensure logger holds locks and simulated CAN burst is runnable */
static void setup_step(void) {
    sem_post(&g_diag_go);
    sem_wait(&g_diag_locked);
    sem_post(&g_can_go);
}

/* Untimed teardown: wait for both workers before the next sample */
static void teardown_step(void) {
    sem_wait(&g_can_done);
    sem_wait(&g_diag_done);
}

/* Timed regions isolate only the steering lock wait and torque update */
static void steer_lock_mutex(void) {
    g_sink ^= (uint32_t)torque_mutex_apply(&g_torque_state, 1500);
}

static void steer_lock_sem(void) {
    g_sink ^= (uint32_t)torque_sem_apply(&g_torque_state, 1500);
}

static int spawn_pinned_fifo_worker(pthread_t *tid, void *(*fn)(void *), int prio) {
    pthread_attr_t attr;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    sp.sched_priority = prio;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &sp);
    int rc = pthread_create(tid, &attr, fn, NULL);
    pthread_attr_destroy(&attr);
    return rc;
}

int main(void) {
    pthread_mutex_init(&g_torque_mtx, NULL);
    sem_init(&g_torque_sem, 0, 1);
    sem_init(&g_diag_go, 0, 0);
    sem_init(&g_diag_locked, 0, 0);
    sem_init(&g_diag_done, 0, 0);
    sem_init(&g_can_go, 0, 0);
    sem_init(&g_can_done, 0, 0);
    sem_init(&g_workers_ready, 0, 0);

    qnx_flow_suite_t suite;
    qnx_flow_init(&suite);

    pthread_t diag_tid;
    pthread_t can_tid;
    if (spawn_pinned_fifo_worker(&diag_tid, diag_logger_thread, 10) != 0) {
        fprintf(stderr, "failed to spawn diagnostics logger thread\n");
        return 1;
    }
    if (spawn_pinned_fifo_worker(&can_tid, simulated_can_burst_thread, 30) != 0) {
        fprintf(stderr, "failed to spawn simulated CAN burst thread: %d\n", errno);
        return 1;
    }
    sem_wait(&g_workers_ready);
    sem_wait(&g_workers_ready);

    QNX_AB_CASE_HOOKS(&suite, steer_ctl_same, setup_step, steer_lock_mutex, steer_lock_mutex, teardown_step, DEMO_PAIRS);
    QNX_AB_CASE_HOOKS(&suite, steer_refactor_semaphore, setup_step, steer_lock_mutex, steer_lock_sem, teardown_step, DEMO_PAIRS);

    int rc = qnx_flow_run(&suite);

    g_demo_stop = 1;
    __asm__ volatile("" ::: "memory");
    sem_post(&g_diag_go);
    sem_post(&g_can_go);
    pthread_join(diag_tid, NULL);
    pthread_join(can_tid, NULL);

    pthread_mutex_destroy(&g_torque_mtx);
    sem_destroy(&g_torque_sem);
    sem_destroy(&g_diag_go);
    sem_destroy(&g_diag_locked);
    sem_destroy(&g_diag_done);
    sem_destroy(&g_can_go);
    sem_destroy(&g_can_done);
    sem_destroy(&g_workers_ready);

    return rc;
}
