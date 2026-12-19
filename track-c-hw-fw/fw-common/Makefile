# Host-side unit tests (gcc/clang). On target, add src/*.c to the ESP-IDF project.
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -Iinclude
all: test
build/test_link: test/test_link.c src/bny_link.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
build/test_sts: test/test_sts.c src/sts_bus.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
build/test_policy: test/test_policy.c src/bny_policy.c src/bny_policy_pie.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@ -lm
build/test_imu: test/test_imu.c src/lsm6dsv16x.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
build/test_ina226: test/test_ina226.c src/ina226.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
test: build/test_link build/test_sts build/test_policy build/test_imu build/test_ina226 ; ./build/test_link && ./build/test_sts && ./build/test_policy && ./build/test_imu && ./build/test_ina226
clean: ; rm -rf build
.PHONY: all test clean
