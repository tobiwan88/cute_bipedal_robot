# Host-side unit tests (gcc/clang). On target, add src/*.c to the STM32CubeIDE / ESP-IDF project.
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -Iinclude
all: test
build/test_link: test/test_link.c src/bny_link.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
build/test_sts: test/test_sts.c src/sts_bus.c ; @mkdir -p build && $(CC) $(CFLAGS) $^ -o $@
test: build/test_link build/test_sts ; ./build/test_link && ./build/test_sts
clean: ; rm -rf build
.PHONY: all test clean
