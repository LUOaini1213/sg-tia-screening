"""Constants with their sources. Anything not from a cited document is labelled as an assumption.

LTA = Land Transport Authority, "Transport Impact Assessment Guidelines for Developments", 2019 Edition.
HCM = Transportation Research Board, "Highway Capacity Manual 2000", Chapter 16 (signalised intersections).
"""

# --- LTA TIA Guidelines, section 5.4 "Road Junction Analysis" (printed p. 28-29) ---
SAT_FLOW_ARTERIAL = 2000.0          # pcu/hr/lane, "Basic lane saturation flow rate ... for arterial roads"
PEAK_FLOW_FACTOR = 0.95             # "Peak flow factor: 0.95 in general"
CYCLE_MIN_S = 90.0                  # "optimised cycle time within the range of 90-150 seconds"
CYCLE_MAX_S = 150.0
CYCLE_STEP_S = 10.0                 # assumption: cycle times rounded up to 10 s
# Table 5.1, Passenger Car Equivalent Unit Factors
PCU = {"car": 1.0, "taxi": 1.0, "lgv": 1.5, "bus_large": 2.5, "motorcycle": 0.7}
# Section 5.4 "Junction Evaluation Criteria"
LTA_MAX_CYCLES_TO_CLEAR = 3.0       # "able to clear the individual junction within three (3) traffic light cycles"
LTA_MAX_DELAY_INCREASE_CYCLES = 1.0 # "does not increase the individual junction's delay by 1 or more traffic light cycles"
# Section 5.2: "Typical growth factors between 0% and 0.5% per annum"
GROWTH_TYPICAL_MAX = 0.005
# Annex A: TIA required for condominiums of 700 units or more; mixed-use note: 200 pcu/hr in or out
TIA_THRESHOLD_CONDO_UNITS = 700
TIA_THRESHOLD_PCU_PER_HR = 200
# Addendum (Jan 2020) Table 1.1: Type 1 TIA has 5 junctions or fewer
TIA_TYPE1_MAX_JUNCTIONS = 5

# --- HCM 2000 ---
F_LEFT_EXCLUSIVE = 0.85             # Exhibit 16-7, f_RT for an exclusive lane (the near-side turn: left in Singapore)
F_LEFT_SHARED_SLOPE = 0.15          # Exhibit 16-7, f_RT = 1.0 - 0.15 P_RT for a shared lane
F_RIGHT_PROTECTED = 0.95            # Exhibit 16-7, f_LT for a protected exclusive lane (the far-side turn: right)
HCM_K_PRETIMED = 0.5                # Eq. 16-12, incremental delay factor for pretimed control
HCM_I_ISOLATED = 1.0                # Eq. 16-12, upstream filtering factor for an isolated junction
ANALYSIS_PERIOD_H = 0.25            # Eq. 16-12, T = 0.25 h (peak 15 minutes; flows are divided by the peak flow factor)
PED_START_S = 3.2                   # Eq. 16-2, G_p = 3.2 + L / S_p (pedestrian-volume term left out)
PED_SPEED_M_S = 1.2                 # Eq. 16-2, S_p
MIN_GREEN_VEHICLE_S = 7.0           # assumption
# Exhibit 16-2, level of service by control delay per vehicle (s): upper bounds of A to E
LOS_BOUNDS = [(10.0, "A"), (20.0, "B"), (35.0, "C"), (55.0, "D"), (80.0, "E")]

# --- Other assumptions ---
QUEUE_SPACE_M_PER_PCU = 6.5         # assumption: jam spacing used to turn a queue in pcu into metres
