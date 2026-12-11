#!/usr/bin/env python3
"""Write the final design as a stand-alone ngspice deck (final_opamp.sp)."""
import json
from sizer.amp import netlist, MODELS
from sizer.optimize import decode

d = json.load(open("results/yield_design.json"))
text = netlist(decode(d["x"]), out="final").replace(MODELS, "GF180_MODELS")
open("final_opamp.sp", "w").write("* Replace GF180_MODELS with the path to the ngspice models before running\n" + text)
print("wrote final_opamp.sp")
