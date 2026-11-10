#include <iostream>
#include <vector>
#include <numeric>
#include <algorithm>
#include "qnx_test.h"

class RealTimePIDController {
public:
    RealTimePIDController(double kp, double ki, double kd)
        : kp_(kp), ki_(ki), kd_(kd), prev_error_(0.0), integral_(0.0) {}

    double compute(double setpoint, double actual, double dt) {
        double error = setpoint - actual;
        integral_ += error * dt;
        double derivative = (error - prev_error_) / dt;
        prev_error_ = error;
        return (kp_ * error) + (ki_ * integral_) + (kd_ * derivative);
    }

private:
    double kp_, ki_, kd_;
    double prev_error_, integral_;
};

static const char *test_cpp_pid_controller(void) {
    RealTimePIDController pid(1.2, 0.05, 0.1);
    double setpoint = 100.0;
    double current = 0.0;

    for (int step = 0; step < 50; ++step) {
        double output = pid.compute(setpoint, current, 0.01);
        current += output * 0.01;
    }

    QNX_ASSERT(current > 10.0, "PID output convergence failed");
    return NULL; // PASS
}

static const char *test_cpp_lambda_stl(void) {
    std::vector<int> numbers(100);
    std::iota(numbers.begin(), numbers.end(), 1);

    auto sum = std::accumulate(numbers.begin(), numbers.end(), 0, [](int a, int b) {
        return a + b;
    });

    QNX_ASSERT(sum == 5050, "C++ STL accumulate with lambda mismatch");
    return NULL; // PASS
}

int main() {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    qnx_test_begin_report();

    // Test 1: C++ PID Controller with 150us budget
    QNX_RUN_TEST(&suite, test_cpp_pid_controller, 150.0);

    // Test 2: C++ STL Accumulate & Lambda with 100us budget
    QNX_RUN_TEST(&suite, test_cpp_lambda_stl, 100.0);

    qnx_test_end_report(&suite);

    return (suite.failed == 0) ? 0 : 1;
}

