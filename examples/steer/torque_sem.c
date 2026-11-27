#ifndef STEER_TORQUE_STATE_DEFINED
#define STEER_TORQUE_STATE_DEFINED
typedef struct {
    int32_t steering_angle_mdeg;
    int32_t torque_cmd_mnm;
    uint32_t seq;
} torque_state_t;
#endif

static sem_t g_torque_sem;

static inline int32_t torque_sem_apply(torque_state_t *st, int32_t cmd_mdeg) {
    sem_wait(&g_torque_sem);
    st->steering_angle_mdeg = cmd_mdeg;
    st->torque_cmd_mnm = cmd_mdeg * 2;
    st->seq++;
    int32_t out = st->torque_cmd_mnm;
    sem_post(&g_torque_sem);
    return out;
}
