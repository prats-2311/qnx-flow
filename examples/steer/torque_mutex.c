#ifndef STEER_TORQUE_STATE_DEFINED
#define STEER_TORQUE_STATE_DEFINED
typedef struct {
    int32_t steering_angle_mdeg;
    int32_t torque_cmd_mnm;
    uint32_t seq;
} torque_state_t;
#endif

static pthread_mutex_t g_torque_mtx = PTHREAD_MUTEX_INITIALIZER;

static inline int32_t torque_mutex_apply(torque_state_t *st, int32_t cmd_mdeg) {
    pthread_mutex_lock(&g_torque_mtx);
    st->steering_angle_mdeg = cmd_mdeg;
    st->torque_cmd_mnm = cmd_mdeg * 2;
    st->seq++;
    int32_t out = st->torque_cmd_mnm;
    pthread_mutex_unlock(&g_torque_mtx);
    return out;
}
