# squeeze virtual test bench: the real firmware compiled twice (parent, child) against ESP-IDF shims.
#   make                     -> ./sim         (firmware in ../main)
#   make before              -> ./sim_before  (firmware as committed in git HEAD, for before/after runs)
#   python3 experiments.py   (see sim/README.md)
CC ?= cc
# no _FORTIFY_SOURCE: it turns read() into __read_chk(), which goes past the shim to the real terminal and hangs
CFLAGS = -std=gnu11 -O1 -g -Wall -Wextra -Wno-unused-parameter -D_GNU_SOURCE -U_FORTIFY_SOURCE
FWDIR ?= ../main
TAG ?= cur
SIM ?= sim
CHILD ?= 0xFF8000
SLEEP ?= 2000
DEEP ?= 4000
MODE ?= LIVE
SRC = main grip shaper turn pattern supply proto stall bmp581 ina232 hw radio settings cli
FW = $(wildcard $(addprefix $(FWDIR)/,$(addsuffix .c,$(SRC)))) shim.c

$(SIM): world.c build/$(TAG)/unitA.o build/$(TAG)/unitB.o
	$(CC) $(CFLAGS) -o $@ world.c build/$(TAG)/unitA.o build/$(TAG)/unitB.o -lpthread -lm
	@if nm $@ | grep -q " U __read_chk"; then echo "STOP: the firmware reads the real terminal, not the simulated USB port"; rm -f $@; exit 1; fi

build/$(TAG)/unit%.o: $(FW) world.h $(wildcard shim/*.h shim/*/*.h) sdkconfig.in.h Makefile
	@mkdir -p build/$(TAG)/$*/obj
	@role=$$( [ "$*" = A ] && echo PARENT || echo CHILD ); swell=$$( [ "$*" = A ] && echo 90 || echo 65 ); \
	 sed "s/@ROLE@/$$role/; s/@SWELL@/$$swell/; s/@CHILD@/$(CHILD)/; s/@SLEEP@/$(SLEEP)/; s/@DEEP@/$(DEEP)/; s/@MODE@/$(MODE)/" sdkconfig.in.h > build/$(TAG)/$*/sdkconfig.h
	@for f in $(FW); do $(CC) $(CFLAGS) -Ibuild/$(TAG)/$* -Ishim -I. -I$(FWDIR) -DFW_RAM=fw_ram_$* -c $$f -o build/$(TAG)/$*/obj/$$(basename $$f .c).o || exit 1; done
	@# the firmware's variables (not the shim's) in a section of their own, so that a restart can wipe them
	@ld -r -o build/$(TAG)/$*/fw.o $$(ls build/$(TAG)/$*/obj/*.o | grep -v /shim.o)
	@objcopy --set-section-flags .bss=alloc,load,contents,data --rename-section .bss=fw_ram_$* --rename-section .data=fw_ram_$* \
	 --rename-section .data.rel.local=fw_ram_$* build/$(TAG)/$*/fw.o
	@ld -r -o build/$(TAG)/$*/raw.o build/$(TAG)/$*/fw.o build/$(TAG)/$*/obj/shim.o
	@nm -u build/$(TAG)/$*/raw.o | awk '{print "u$*_" $$2 " " $$2}' > build/$(TAG)/$*/undef.map
	@objcopy --prefix-symbols=u$*_ build/$(TAG)/$*/raw.o build/$(TAG)/$*/pref.o
	@objcopy --redefine-syms=build/$(TAG)/$*/undef.map build/$(TAG)/$*/pref.o $@
	@echo "unit $* ($(TAG)): firmware compiled and linked"

before:
	@mkdir -p build/before_src
	@for f in $(SRC) board; do \
	   git show HEAD:squeeze/firmware/main/$$f.c > build/before_src/$$f.c 2>/dev/null || true; \
	   git show HEAD:squeeze/firmware/main/$$f.h > build/before_src/$$f.h 2>/dev/null || true; done
	@find build/before_src -size 0 -delete
	$(MAKE) FWDIR=build/before_src TAG=before SIM=sim_before CHILD=0xFF5A00
# memory errors and undefined behaviour stop the run (fuzz.py)
asan:
	$(MAKE) TAG=asan SIM=sim_asan CFLAGS="$(CFLAGS) -fsanitize=address,undefined -fno-sanitize-recover=undefined --param asan-globals=0"
asan_pattern:
	$(MAKE) TAG=asanp SIM=sim_asanp MODE=PATTERN CFLAGS="$(CFLAGS) -fsanitize=address,undefined -fno-sanitize-recover=undefined --param asan-globals=0"
.PHONY: before asan asan_pattern
