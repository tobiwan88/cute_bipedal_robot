# Host tests/bench for the C++ app layer. Target build: ../fw-idf (gnu++26).
CXX ?= c++
CC ?= cc
CXXFLAGS ?= -std=c++23 -O2 -Wall -Wextra -Werror -Iinclude -I../fw-common/include
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -I../fw-common/include
CORE_INC := include/bny_config_gen.hpp
FACE_INC := include/bny_face_assets_gen.hpp
CPP_SRC := src/bny_policy_iface.cpp src/bny_face.cpp src/bny_cmd.cpp src/bny_estimator.cpp src/bny_obs.cpp
C_SRC := ../fw-common/src/bny_policy.c ../fw-common/src/bny_policy_pie.c ../fw-common/src/bny_link.c
HDRS := include/bny_config.hpp include/bny_cmd.hpp include/bny_seqlock.hpp include/bny_face.hpp include/bny_policy_iface.hpp include/bny_estimator.hpp include/bny_obs.hpp ../fw-common/include/bny_policy.h ../fw-common/include/bny_policy_pie.h
CPP_OBJ := $(CPP_SRC:src/%.cpp=build/%.o)
C_OBJ := $(C_SRC:../fw-common/src/%.c=build/%.o)

$(CORE_INC): gen_config.py ../../config/bunny.json ../../config/requirements.json
	python3 gen_config.py

# gen_face_assets.py needs Pillow: prefer the repo .venv (requirements.txt), else python3.
FACE_PY := $(if $(wildcard ../../.venv/bin/python3),../../.venv/bin/python3,python3)
$(FACE_INC): gen_face_assets.py assets/face/sheet_wink.png assets/face/sheet_happy.png assets/face/sheet_sleep.png assets/face/sheet_parts.png
	$(FACE_PY) gen_face_assets.py

build/%.o: src/%.cpp $(HDRS) $(CORE_INC) $(FACE_INC)
	@mkdir -p build && $(CXX) $(CXXFLAGS) -c $< -o $@

build/%.o: ../fw-common/src/%.c
	@mkdir -p build && $(CC) $(CFLAGS) -c $< -o $@

build/test_app: test/test_app.cpp build/core.a $(HDRS) $(CORE_INC) $(FACE_INC)
	@mkdir -p build && $(CXX) $(CXXFLAGS) test/test_app.cpp build/core.a -o $@ -lm

build/test_estimator: test/test_estimator.cpp test/fixtures_obs.h build/core.a $(HDRS) $(CORE_INC)
	@mkdir -p build && $(CXX) $(CXXFLAGS) test/test_estimator.cpp build/core.a -o $@ -lm

build/bench: test/bench.cpp build/core.a $(HDRS) $(CORE_INC)
	@mkdir -p build && $(CXX) $(CXXFLAGS) test/bench.cpp build/core.a -o $@ -lm

build/core.a: $(CPP_OBJ) $(C_OBJ)
	ar rcs $@ $^

test: build/test_app build/test_estimator build/bench
	./build/test_app
	./build/test_estimator
	./build/bench

clean:
	rm -rf build include/bny_config_gen.hpp include/bny_face_assets_gen.hpp

.PHONY: all test clean
all: test
