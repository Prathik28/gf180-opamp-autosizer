# Automated sizing of a two-stage Miller op-amp (GF180MCU, ngspice, Python)

A Python flow that sizes a two-stage Miller-compensated op-amp by itself, checks it over process,
voltage and temperature (PVT), measures Monte Carlo yield and then re-sizes it to fix the yield loss.
No Python packages are needed beyond the standard library.

[![design](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/design.yml/badge.svg)](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/design.yml) [![pvt](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/pvt.yml/badge.svg)](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/pvt.yml) [![montecarlo](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/montecarlo.yml/badge.svg)](https://github.com/Prathik28/gf180-opamp-autosizer/actions/workflows/montecarlo.yml)

GF180MCU 3.3 V devices, VDD 3.3 V, 5 pF load.

## Final design: every check passes

| Check | Target | Result | |
|---|---|---|---|
| DC gain | >= 70 dB | 79.0 dB | ✅ |
| Unity-gain bandwidth | >= 20 MHz | 31.8 MHz | ✅ |
| Phase margin | >= 60 deg | 78.6 deg | ✅ |
| Slew rate | >= 15 V/us | 18.0 V/us | ✅ |
| Power | <= 1.5 mW | 0.42 mW | ✅ |
| PVT corners | all specs at 45 points | 45 / 45 | ✅ |
| Monte Carlo (process + mismatch) | all specs | 500 / 500 | ✅ |
| Cc and Rz moved by +/-20 % | all specs | 9 / 9 | ✅ |
| Signal-path transistors in saturation | all | 7 / 7 | ✅ |

The badges above are GitHub Actions runs that re-simulate this design on every push (`tests/verify.py`;
the Monte Carlo job uses 200 of the 500 seeds).

## Figures

![PVT map](figures/pvt.svg)

![yield histogram](figures/yield.svg)

![Bode plot](figures/bode.svg)

![trade-offs](figures/tradeoff.svg)

## Stress test: temperature and supply extremes, and component spread

`mc_stress.py`, `results/mc_stress.json`. 300 Monte Carlo runs per row with the PDK statistical models (global
process variation and per-device mismatch). Cc, Rz and the bias current are ideal elements in the netlist, so in
the last column each gets an extra random error with a **5 % one-sigma that I assumed**; it is not PDK data.

| Temperature, supply | PDK variation only | plus 5 % spread on Cc, Rz, Ib |
|---|---|---|
| 27 C, 3.3 V | 100.0 % | 100.0 % |
| 125 C, 2.97 V | 100.0 % | 98.7 % |
| 125 C, 3.63 V | 100.0 % | 98.7 % |
| -40 C, 2.97 V | 100.0 % | 100.0 % |
| -40 C, 3.63 V | 100.0 % | 100.0 % |

**Finding.** With the assumed spread, about 1 to 2 % of hot runs fail, and only on slew rate (it scales with
bias current / Cc). `robust_fix.py` scales the bias current up and checks again on fresh seeds (125 C, spread on):

| Bias current | Power (mW) | Slew rate, typical (V/us) | Yield at 2.97 V / 3.63 V |
|---|---|---|---|
| 1.00x | 0.422 | 18.0 | 97.7 % / 97.7 % |
| 1.04x | 0.439 | 18.7 | 99.3 % / 99.3 % |
| 1.08x | 0.456 | 19.4 | 99.7 % / 99.7 % |
| 1.12x | 0.473 | 20.1 | 100.0 % / 100.0 % |

So 12 % more bias current (about 12 % more power) removes the failures in 300 runs. The published design
keeps the smaller bias; this is what I would change if the capacitor and bias tolerance really were 5 %.

## Circuit and search space

NMOS input pair (M1, M2), PMOS mirror load (M3, M4), NMOS tail (M5), PMOS second stage (M6),
NMOS output sink (M7), bias diode (M8), Cc in series with Rz.

Ten variables are searched on a log scale: W1, L1, W3, L3, W5, L5, W7, Cc, Rz, Ibias.
W6 is derived, `W6 = 2 W3 W7 / W5`, so M6 runs at the same current density as M3/M4 and the
systematic offset cancels.

Specs: gain >= 70 dB, GBW >= 20 MHz, phase margin >= 60 deg, slew rate >= 15 V/us, power <= 1.5 mW.
The optimiser is differential evolution; spec shortfall dominates the cost, then power, then gate area.

## Results

Three sizing strategies, each verified against the same specs:

| | typical-only | corner-aware | yield-aware (final) |
|---|---|---|---|
| Gain (dB), typical | 78.6 | 72.8 | 79.0 |
| GBW (MHz), typical | 23.2 | 30.4 | 31.8 |
| Phase margin (deg), typical | 78.3 | 76.5 | 78.6 |
| Slew rate (V/us), typical | 15.0 | 16.2 | 18.0 |
| Power (mW), typical | 0.35 | 0.39 | 0.42 |
| PVT points passing (of 45) | **23** | **45** | **45** |
| Monte Carlo yield, 500 runs | 47.8 % | 81.2 % * | **100 %** * |

\* Same fresh seeds (1001-1500) for both, not used to choose the margins. On the first seed set
(1-500) the corner-aware design measured 84.4 %.

PVT = {typical, ff, ss, fs, sf} x {-40, 27, 125 C} x {2.97, 3.3, 3.63 V}.
Worst case of the final design over all 45 points: gain 77.1 dB, GBW 22.6 MHz, PM 73.5 deg,
slew rate 17.0 V/us, power 0.48 mW.
Monte Carlo uses the PDK statistical models (global process variation plus per-device mismatch).
Input offset sigma of the final design: 6.3 mV.

**What was learned**
- A design that meets every spec at the typical corner failed 22 of 45 PVT points.
- Passing all corners was still not enough: Monte Carlo lost about 1 in 5 parts, mostly on slew rate.
  Adding 2.5 sigma of margin to the failing specs and re-sizing fixed it, for about 9 % more power
  than the corner-aware design (about 20 % more than the typical-only one).

### Power versus bandwidth (typical corner, slew rate >= 0.75 x GBW target)

| GBW target (MHz) | 5 | 10 | 20 | 40 | 60 |
|---|---|---|---|---|---|
| Minimum power found (mW) | 0.11 | 0.18 | 0.36 | 0.70 | 1.04 |

### Compensation capacitor sweep (corner-aware design, other values fixed)

| Cc (pF) | 0.20 | 0.30 | 0.40 | 0.50 | 0.65 | 0.85 | 1.10 |
|---|---|---|---|---|---|---|---|
| GBW (MHz) | 42.9 | 37.0 | 33.2 | 30.4 | 27.3 | 24.5 | 22.2 |
| Phase margin (deg) | 46.1 | 59.1 | 68.8 | 76.5 | 85.4 | 94.3 | 102.4 |
| Slew rate (V/us) | 17.3 | 16.7 | 16.4 | 16.2 | 15.3 | 13.0 | 10.4 |

### Checks on the final design
- All seven signal-path transistors are in saturation (`results/checks.json`).
- Hand estimate GBW = gm1 / (2 pi Cc) = 32.7 MHz; simulation gives 31.8 MHz.
- Cc and Rz each moved by +/-20 % (9 combinations): every spec still passes.

## Noise, CMRR, PSRR and output swing

Measured on the final design (`extras.py`, `results/extras.json`). These were not optimisation targets.

| Quantity | Typical | Worst of 45 PVT points | With mismatch, 200 runs (median / worst) |
|---|---|---|---|
| CMRR at DC | 93.4 dB | 87.4 dB | 93.0 / 80.5 dB |
| PSRR from VDD, DC | 80.3 dB | 78.5 dB | 80.2 / 77.2 dB |
| PSRR from VDD, 1 MHz | 30.0 dB | 28.1 dB | 30.0 / 29.2 dB |
| PSRR from ground, DC | 104.2 dB | 91.6 dB | 96.8 / 82.2 dB |
| Input noise at 1 kHz (nV/rtHz) | 462 | 506 | |
| Input noise at 1 MHz (nV/rtHz) | 24.8 | 29.7 | |
| Input noise, 1 Hz to 10 MHz (uV rms) | 90 | 107 | |
| Output swing (VDD 3.3 V) | 0.15 to 3.15 V (3.0 Vpp) | 2.6 Vpp at 2.97 V supply | |

Output swing is the range over which a gain-of-10 amplifier keeps its slope within 5 %.

- Weakest point: supply rejection falls to 30 dB at 1 MHz.
- Noise at low frequency is flicker noise from small devices; a larger input pair would lower it.
- The bias current source is ideal, so the PSRR figures are optimistic.

## Run it

```
make all GF180_MODELS=/path/to/globalfoundries-pdk-libs-gf180mcu_fd_pr/models/ngspice
```
About 12 minutes on an 8-core laptop. `make verify` only re-checks the finished design (about 1 minute). Models: https://github.com/google/globalfoundries-pdk-libs-gf180mcu_fd_pr

`sizer/amp.py` netlist and measurements, `sizer/optimize.py` optimiser and PVT, `run.py` sizing,
`analyze.py` Monte Carlo and sweeps, `yield_opt.py` yield-aware re-size, `check.py` independent checks,
`extras.py` noise, CMRR, PSRR and swing, `mc_stress.py` and `robust_fix.py` the stress test, `plots.py` the figures,
`final_opamp.sp` the finished design.

## Limits
- Schematic-level simulation only: no layout, no parasitic extraction.
- Bias current source, Cc and Rz are ideal elements. Their spread is only covered by the +/-20 % check and by the
  assumed 5 % in the stress test, which found slew-rate failures at 125 C (see above).
- The main Monte Carlo (500 runs) is at 27 C and 3.3 V; 500 of 500 passing does not mean zero failures in production.
- Noise, CMRR, PSRR and swing are measured but were not part of the optimisation.

## License

Apache-2.0, see [LICENSE](LICENSE). Copyright 2026 Prathik Amte.
