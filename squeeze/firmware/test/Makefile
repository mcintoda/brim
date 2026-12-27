# Host unit tests (no hardware, no ESP-IDF):   make -C test        make -C test coverage   (which lines no test reaches)
M = ../main
SAN = -fsanitize=address,undefined -fno-sanitize-recover=undefined
CFLAGS = -U_FORTIFY_SOURCE -D_GNU_SOURCE -Wall -Wextra -Werror -O1 -g $(SAN) -I$(M)
LOGIC = $(addprefix $(M)/,grip.c shaper.c turn.c pattern.c supply.c stall.c proto.c)
IO = $(addprefix $(M)/,cli.c settings.c hw.c bmp581.c ina232.c radio.c proto.c)
SHIM = -Ibuild -I../sim/shim -Wno-unused-parameter
HDR = $(wildcard $(M)/*.h ../sim/shim/*.h ../sim/shim/*/*.h)

run: build/test_logic build/test_io
	timeout 60 ./build/test_logic
	timeout 60 ./build/test_io </dev/null
build/test_logic: test_logic.c $(LOGIC) $(HDR)
	@mkdir -p build
	$(CC) -std=c11 $(CFLAGS) -o $@ test_logic.c $(LOGIC) -lm
build/test_io: test_io.c $(IO) $(HDR) build/sdkconfig.h
	$(CC) -std=gnu11 $(CFLAGS) $(SHIM) -Dread=fake_read -Dwrite=fake_write -o $@ test_io.c $(IO) -lm
build/sdkconfig.h: ../sim/sdkconfig.in.h
	@mkdir -p build
	sed 's/@ROLE@/PARENT/; s/@SWELL@/90/; s/@CHILD@/0xFF8000/; s/@SLEEP@/2000/; s/@DEEP@/4000/; s/@MODE@/LIVE/' $< > $@
coverage: clean
	$(MAKE) run SAN=--coverage
	@cd build && gcov *.gcda 2>/dev/null | grep -A1 "main/.*\.c'" | grep -v "^--" | paste - -
	@cd build && grep -H "#####" *.c.gcov | grep -v "^test_" || true
clean:
	rm -rf build
.PHONY: run coverage clean
