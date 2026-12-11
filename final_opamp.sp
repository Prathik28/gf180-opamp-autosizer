* Replace GF180_MODELS with the path to the ngspice models before running
* two-stage Miller op-amp
.include GF180_MODELS/design.ngspice
.lib GF180_MODELS/sm141064.ngspice typical
.param sw_stat_global=0 sw_stat_mismatch=0

.temp 27.0
.subckt opamp inp inn out vdd
IB vdd nb 11.9033u
X8 nb nb 0 0 nmos_3p3 w=2.6011u l=1.4443u
X5 tail nb 0 0 nmos_3p3 w=2.6011u l=1.4443u
X1 nm inn tail 0 nmos_3p3 w=8.0540u l=0.4722u
X2 n1 inp tail 0 nmos_3p3 w=8.0540u l=0.4722u
X3 nm nm vdd vdd pmos_3p3 w=3.3699u l=0.3778u
X4 n1 nm vdd vdd pmos_3p3 w=3.3699u l=0.3778u
X6_0 out n1 vdd vdd pmos_3p3 w=55.3877u l=0.3778u
X7 out nb 0 0 nmos_3p3 w=21.3761u l=1.4443u
RZ n1 nz 11.5183k
CC nz out 0.5008p
.ends
* open-loop AC bench: the inductor closes the loop at DC only
VDDA vdda 0 3.3
VP inp 0 dc 1.65 ac 1
XA inp inn out vdda opamp
LFB out inn 1e9
CFB inn 0 1
CLA out 0 5e-12
* unity-gain buffer bench: offset and slew rate
VDDB vddb 0 3.3
VS in 0 pulse(1.15 2.15 100n 1n 1n 600n 2u)
XB in buf buf vddb opamp
CLB buf 0 5e-12
.control
op
wrdata final.op i(vdda) v(buf) v(in)
ac dec 25 1 1g
wrdata final.ac v(out)
tran 1n 1.4u
wrdata final.tr v(buf)
.endc
.end
