# Needs ngspice and the GF180MCU ngspice models:
#   make all GF180_MODELS=/path/to/globalfoundries-pdk-libs-gf180mcu_fd_pr/models/ngspice
PY ?= python3
all: size analyze yield check netlist extras
size:     ; $(PY) run.py
analyze:  ; $(PY) analyze.py
yield:    ; $(PY) yield_opt.py
check:    ; $(PY) check.py
netlist:  ; $(PY) export_netlist.py
extras:   ; $(PY) extras.py
verify:
	$(PY) tests/verify.py design
	$(PY) tests/verify.py pvt
	$(PY) tests/verify.py montecarlo
