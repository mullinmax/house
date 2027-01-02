"""Draft branch circuit plan: which box sits on which breaker.

Reads site/models/equipment.json (run python3 model/build.py first) and assigns every electrical
and lighting item to one circuit. Fails if an item is left out or sits on two circuits, so the
list stays in step with the model. Writes model/data/circuits.json.

Sizes for the heat pump, its electric heat and the garage feeder are ASSUMED until the electrician
reads the nameplates. The owner plans a future battery and inverter in the garage that powers the WHOLE house (12/22/2026),
so every circuit stays in this one panel. Each circuit carries a load shed hint for that day:
  keep  = always on (fridge, well, network, heat pump compressor, main lights)
  later = normal loads, on unless the battery runs low
  shed  = big loads a load shed relay or the owner turns off on battery (strip heat, ovens, EV)
"""
import json, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
E = json.load(open(ROOT / "site/models/equipment.json"))
items = {i["id"]: i for i in E["items"]}

def ids(*names):
    out = []
    for n in names:
        if n not in items:
            sys.exit(f"circuits.py: no item {n} in equipment.json")
        out.append(n)
    return out

def o(*nums): return ids(*[f"elec_outlet_{n:02d}" for n in nums])
def s(*nums): return ids(*[f"elec_switch_{n:02d}" for n in nums])
def sm(*nums): return ids(*[f"elec_smoke_{n:02d}" for n in nums])
def L(*names): return ids(*names)

# (id, name, amps, poles, wire, protection, backup, devices, how it gets there, notes)
C = []
def c(cid, name, amps, poles, prot, backup, devices, route, note=""):
    wire = {15: "14 AWG", 20: "12 AWG", 30: "10 AWG", 40: "8 AWG", 50: "6 AWG", 60: "6 AWG", 100: "2 AWG Al SER (ASSUMED)"}[amps]
    C.append(dict(id=cid, name=name, amps=amps, poles=poles, wire=wire, protection=prot, backup=backup, devices=devices, route=route, note=note))

# ---- 240 V
c("K1", "Wall oven", 40, 2, "-", "shed", ["oven"], "slab conduit 1 (oven)")
c("K2", "Induction cooktop", 40, 2, "-", "shed", ["cooktop"] + o(3), "slab conduit 2 (cooktop)",
  "The 240 V receptacle U-11 draws by the cooktop is taken as the cooktop's own connection.")
c("M1", "Heat pump water heater", 30, 2, "-", "keep", ["water_heater"], "attic, down the utility room wall")
c("M2", "Geothermal heat pump (compressor, blower, loop pumps)", 30, 2, "-", "keep", ["heat_pump", "flow_center"], "attic, short run on the deck",
  "Size from the nameplate (ASSUMED 30 A). The flow center pumps are normally powered from the heat pump's terminal block.")
c("M3", "Heat pump electric heat, stage 1", 60, 2, "-", "shed", [], "attic, beside M2", "15 kW strip heater: usually two circuits (ASSUMED 60 A + 30 A), read the AXCH151 nameplate.")
c("M4", "Heat pump electric heat, stage 2", 30, 2, "-", "shed", [], "attic, beside M2")
c("M5", "Well pump", 15, 2, "-", "keep", ["tank_tee"], "attic, down the utility room wall to the pressure switch", "1/2 HP 240 V submersible through the pressure switch (ASSUMED 15 A).")
c("G0", "Garage subpanel feeder", 100, 2, "-", "later", [], "see the garage plan",
  "Feeds the garage subpanel (EV charger, garage outlets and lights, door opener). 100 A ASSUMED; the EV charger set to share power. "
  "The house to garage conduit should be sized for a future 200 A feeder in each direction (inverter in the garage feeding this panel), so run a spare large conduit now.")

# ---- kitchen (two small appliance circuits minimum, NEC 210.11(C)(1))
c("K3", "Kitchen counters, west and south walls", 20, 1, "GFCI + AFCI", "later", o(4, 5, 6, 7, 8, 9), "slab conduit 4 (sink) with the other 120 V circuits, then behind the base cabinets")
c("K4", "Kitchen counters, north wall and pantry", 20, 1, "GFCI + AFCI", "later", o(12, 13, 19), "attic over the powder room, down the clerestory wall")
c("K5", "Kitchen island and beverage fridge", 20, 1, "GFCI + AFCI", "later", o(10, 11) + ["beverage"], "slab conduit 3 (island)")
c("K6", "Dishwasher", 20, 1, "GFCI", "later", ["dishwasher"], "slab conduit 4 (sink)")
c("K7", "Disposal and RO pump", 20, 1, "GFCI", "later", ["disposal", "ro_system"], "slab conduit 4 (sink)")
c("K8", "Refrigerator", 20, 1, "AFCI", "keep", ["fridge"], "attic over the pantry, down the clerestory wall")
c("K10", "Robot vacuum dock and coffee counter", 20, 1, "GFCI + AFCI", "later", o(77), "attic over the powder room, down the clerestory wall")
c("P1", "Chest freezer", 20, 1, "GFCI", "keep", ["chest_freezer"] + o(18), "attic over the pantry, down its back wall")

c("K11", "Dining area receptacles", 20, 1, "AFCI", "later", o(79, 80, 81), "attic over the loft, down the clerestory wall; the vaulted ceiling by the furring strips",
  "Added for the owner 12/22/2026. A 20 A circuit, as code asks for dining outlets.")

# ---- laundry, utility, attic
c("U1", "Combo washer dryer", 20, 1, "GFCI + AFCI", "later", ["washer_dryer"] + o(34), "attic, down the laundry south wall", "The maker asks for its own circuit.")
c("U2", "Laundry receptacles", 20, 1, "GFCI + AFCI", "later", o(33, 35, 62), "attic, down the laundry walls")
c("U3", "Utility room (light, UV, softener, recirculation pump)", 20, 1, "GFCI", "keep", o(61) + s(30) + ["can_light_21", "uv_sterilizer", "softener_space", "recirc_pump"], "attic, down the utility room walls")
c("A1", "Server rack", 20, 1, "-", "keep", ["server_rack_outlet"], "up inside the wall over the panel to the attic side of the master bedroom's west wall, just east of the rack", "Dedicated to the server rack (owner, 12/22/2026): one outlet with four plugs near it; the rack's UPS plugs in there.")
c("A2", "Attic mechanical (ERV, condensate pump, makeup air fan and damper)", 20, 1, "-", "keep", ["erv", "condensate_pump"], "attic deck")
c("A3", "Attic lights and service outlets", 15, 1, "GFCI", "later", o(70, 75) + s(32) + L("attic_light_1", "attic_light_2", "attic_light_3"), "attic deck, up the walls to the lights",
  "Outlet 75, near the heat pump, is the service receptacle NEC 210.63 asks for within 25 ft of the equipment.")
c("A4", "Attic computer outlet by the study", 20, 1, "-", "later", o(71), "attic deck", "For a computer in the attic cabled down to the study through the conduit (owner, 12/22/2026). Its own breaker: a desktop can pull about 1 kW.")

BATH_NOTE = "The whole room on one breaker, lights included. Code allows that when a 20 A circuit serves one bathroom only."
# ---- baths (NEC 210.11(C)(3): a 20 A circuit for bathroom receptacles)
c("B1", "Master bath receptacles", 20, 1, "GFCI", "later", o(15, 83, 16, 24, 25, 26, 27), "loft floor truss space over the master bath, down its walls")
c("B2", "Hall bath", 20, 1, "GFCI + AFCI", "later", o(17) + s(11) + L("can_light_18", "sconce_bath2_n", "sconce_bath2_s", "erv_boost_bath2"),
  "attic, down the bedroom hall north wall", BATH_NOTE)
c("B4", "Powder room", 20, 1, "GFCI + AFCI", "later", o(14) + s(14) + L("can_light_19", "sconce_powder_n", "sconce_powder_s", "erv_boost_powder"),
  "attic, down the powder room walls", BATH_NOTE)
c("B3", "Master bath and master closet lights", 15, 1, "AFCI", "later",
  L("can_light_15", *(["sconce_bath1_m"] if "sconce_bath1_m" in items else []), "sconce_bath1_n", "sconce_bath1_s", "shower_niche_led", "shower_wash_e1", "shower_wash_e2", "shower_wash_e3",
    "shower_wash_w1", "shower_wash_w2", "shower_wash_w3", "can_light_17", "can_light_23", "can_light_24", "erv_boost_bath1") + s(15, 16, 17, 18, 21) + o(56),
  "loft floor truss space and the attic over the master closet")

# ---- bedrooms (AFCI)
c("R1", "Master bedroom", 15, 1, "AFCI", "later", o(50, 51, 52, 53, 54, 55) + s(8) + L("can_light_11", "sconce_bed1_n", "sconce_bed1_s", "fan_bed1"),
  "attic over the master closet, down the bedroom's south wall, then sideways through the studs (vaulted ceiling, no attic above)")
c("R2", "North bedroom", 15, 1, "AFCI", "later", o(41, 42, 43, 44) + s(4, 10) + L("fan_bed2", "closet_light_north"),
  "attic, down the bedroom hall north wall, sideways through the studs")
c("R3", "West bedroom", 15, 1, "AFCI", "later", o(36, 37, 38, 39, 40) + s(2, 9) + L("fan_bed3", "closet_light_west"), "attic over the room")
c("R4", "Study", 20, 1, "AFCI", "keep", o(45, 46, 47, 48, 49) + s(6) + L("fan_study"),
  "attic, down the bedroom hall north wall, sideways through the studs")

# ---- living, loft, halls, great room
c("L1", "Living room receptacles", 20, 1, "AFCI", "later", o(1, 20, 21, 22, 23, 78), "attic over the laundry, down the living room north wall")
c("L2", "Living room and loft lights", 15, 1, "AFCI", "keep",
  L("can_light_09", "can_light_10", "cove_living_clerestory", "cove_living_north", "sconce_living_e", "sconce_living_w", "fan_living", "can_light_29") + s(1, 29, 31),
  "attic over the laundry; the coves from the attic side of the clerestory wall (ASSUMED)",
  "The loft lights are here because the double switch at the foot of the loft stair works both, and both share one circuit.")
c("L3", "Loft receptacles", 15, 1, "AFCI", "later", o(65, 66, 67, 68, 69), "loft floor truss space")
c("L4", "Hall and laundry lights, smoke alarms", 15, 1, "AFCI", "keep",
  L("can_light_25", "can_light_26", "can_light_27", "can_light_hall_mid", "can_light_hall_front_n", "can_light_hall_front_s", "cove_front_hall", "can_light_22") + s(12, 34, 22, 19, 20) + sm(1, 2, 3, 4, 5, 6, 7, 8, 9, 10),
  "attic", "Only the smoke alarms leave this area: they are wired to each other so they all sound "
  "together, and they ride on a lighting circuit so a tripped breaker gets noticed.")
c("L5", "Hall receptacles", 20, 1, "AFCI", "later", o(30, 31, 32, 76), "attic over the halls", "Front hall, bedroom hall and the hall closet, where the stick vacuum charges.")
c("G1", "Kitchen and pantry lights, range hood", 15, 1, "AFCI", "keep",
  L("can_light_01", "can_light_02", "kitchen_undercab", "light_box_pendant_w", *(["light_box_pendant_m"] if "light_box_pendant_m" in items else []), "light_box_pendant_e", "light_box_outside_1", "can_light_20", "hood_insert") + s(24, 25),
  "attic over the powder room, down the clerestory wall; the vaulted ceiling by the furring strips (owner)",
  "The light outside the west kitchen door is here because its switch is (a switch and its light share one circuit). The range hood (4 A) is here too (owner, 12/28/2026), so no 120 V shares the oven's conduit. "
  "Wire it in directly: on a cord and plug it would need its own circuit.")
c("G2", "Entry and family receptacles", 20, 1, "AFCI", "later", o(2, 28, 29, 82), "furring strips on the vaulted ceiling, down the east wall")
c("G3", "Great room ceiling lights, porch and patio lights", 15, 1, "AFCI", "keep",
  L("can_light_03", "can_light_04", "can_light_05", "can_light_06", "light_box_pendant_entry", "can_light_08", "fan_family", "light_box_outside_2", "light_box_outside_3",
    "porch_lantern", "porch_lantern_n", "can_light_34") + s(13, 23, 26, 27, 28, 33),
  "attic over the powder room, down the clerestory wall; the vaulted ceiling by the furring strips (owner)",
  "The ceiling lights over the kitchen walkway, dining and entry are one 4-way set on the utility sheet, switched from the front hall, the west door and the front door, so they share a breaker.")
c("X1", "Outdoor receptacles", 20, 1, "GFCI", "later",
  o(57, 58, 59, 60), "from the nearest inside circuit's path, through the SIP wall")

# ---- garage subpanel (circuits under G0)
c("GA", "Garage EV charger", 60, 2, "-", "shed", ["wall_connector"], "garage subpanel", "Tesla wall connector set to 48 A.")
c("GB", "Garage lights", 15, 1, "-", "later", L("can_light_30", "can_light_31", "can_light_32", "can_light_33", "garage_switch", "garage_switch_2"), "garage subpanel")
c("GC", "Garage outlets", 20, 1, "GFCI", "later", L("garage_outlet_w", "garage_outlet_n1", "garage_outlet_n2", "garage_outlet_n3", "garage_outlet_e"), "garage subpanel, along the walls and roof trusses")
c("GD", "Garage door openers", 20, 1, "GFCI", "keep", L("garage_outlet_opener_1", "garage_outlet_opener_2"), "garage subpanel, along the roof trusses")

# Plug in things that come after the build, not wired in: the study's wall light panels (owner, 12/22/2026)
PLUG_IN = {"study_panel_key", "study_panel_fill"}

# ---- where each breaker sits: spaces number down the panel, odd on the left, even on the right. A 240 V breaker takes two
# spaces one above the other. ASSUMED order and panel sizes, the electrician sets the real ones.
PANELS = dict(house=dict(name="House panel", main=200, spaces=60, item="breaker_panel", feed=None),
              garage=dict(name="Garage subpanel", main=100, spaces=12, item="garage_subpanel", feed="G0"))
for ci in C:
    ci["panel"] = "garage" if ci["id"] in ("GA", "GB", "GC", "GD") else "house"
for key, p in PANELS.items():
    free = list(range(1, p["spaces"] + 1))
    for ci in sorted((x for x in C if x["panel"] == key), key=lambda x: (x["poles"] == 1, x["id"] != "G0")):
        n = free[0]
        ci["spaces"] = [n, n + 2] if ci["poles"] == 2 else [n]
        for k in ci["spaces"]:
            free.remove(k)                    # fails if the panel is full

def check():
    want = {i["id"] for i in E["items"] if i.get("layer") in ("electrical", "lighting", "fans") and i.get("builder") not in ("roller_shade", "globe_pendant") and i["id"] not in {"breaker_panel", "garage_subpanel"} | PLUG_IN}
    seen = {}
    for ci in C:
        for d in ci["devices"]:
            if d in seen:
                sys.exit(f"circuits.py: {d} on both {seen[d]} and {ci['id']}")
            seen[d] = ci["id"]
    missing = sorted(want - set(seen))
    if missing:
        sys.exit("circuits.py: not on any circuit: " + ", ".join(missing))
    return seen

if __name__ == "__main__":
    seen = check()
    json.dump(dict(note=__doc__.strip(), panels=PANELS, circuits=C), open(ROOT / "model/data/circuits.json", "w"), indent=1)
    print(f"{len(C)} circuits, {len(seen)} items")
