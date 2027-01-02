#!/usr/bin/env python3
"""Writes site/models/equipment.json: appliances, mechanical equipment, piping, HVAC ducts and floor trusses.

Plain Python, no Blender. The walkthrough builds all of this in the browser (site/equipment.js), so a change
here only needs:  python model/make_equipment.py

Conventions: positions are plan feet (x east, y south from the outside NW slab corner, z up from the slab).
Sizes are inches. An item's "at" is the centre of its back face at its base, "facing" is the compass
direction of its front (0 north, 90 east, 180 south, 270 west).

Sources: the architect's mechanical plan M-10 (07/30/2026, preliminary), sealed plan sheet U-11, Geo-Hydro Supply
quotes the supplier's quotes with the supplier's 2/26/2026 design summary, the owner's appliance shortlist and
his 8/14/2026 notes to the architect. Anything marked ASSUMED is a placeholder until the real document exists.
"""
import json, os, math

import tomllib
PRICE_PRIVATE = "private"   # prices live in the private house-notes repo (costs.md); the card links there
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.toml"), "rb") as _f:
    CFG = tomllib.load(_f)
CEIL = CFG["ceilings"]["flat_height"]             # flat ceilings (A-11)
TRUSS_IN = CFG["floor_trusses"]["depth_in"]       # 11-7/8 in open web floor trusses (owner, 11/16/2026)
DECK_IN = CFG["floor_trusses"]["deck_in"]
DECK = CEIL + (TRUSS_IN + DECK_IN) / 12           # top of the attic deck and the loft subfloor
ZT = CEIL + TRUSS_IN / 24                         # duct centreline inside the truss space
RH = 8                                            # tallest duct that passes between the 2x4 chords (8-7/8 in clear)
ZTR = DECK + 8.0 / 12 + 0.02                      # centre of the 18 x 16 supply trunk sitting on the deck
FLAT = CFG["ceilings"]["flat_rooms"]
LOFT = CFG["loft"]["rect"]
# Partitions A-11 draws as a bare 3 1/2 in stud are built 2x4 plus 5/8 in drywall each side (make_house.py, the owner
# 11/21/2026), so their faces sit about 5/8 in further into the rooms than the plan lines. built_face(plan face, axis,
# point along the wall) gives the finished face for a plan face: axis "x" for a wall face at x = const, "y" for y = const.
_HOUSE_META = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "house.json")))["meta"]
_PARTS = _HOUSE_META.get("partitions", [])
def built_face(v, axis, along):
    k = 0 if axis == "x" else 2
    for p_ in _PARTS:
        a, b = p_["a11"], p_["built"]
        lo, hi = (a[2], a[3]) if axis == "x" else (a[0], a[1])
        if lo - 0.01 <= along <= hi + 0.01:
            for i in (k, k + 1):
                if abs(a[i] - v) < 0.002:
                    return b[i]
    return v
OVEN_Z = CFG["kitchen"].get("oven_face_bottom", 1.22)            # bottom of the wall oven's face, ft
OVEN_H = CFG["kitchen"].get("oven_face_height_in", 50.75)

items, runs, ducts = [], [], []
APPROX = "Dimensions are approximate: the maker's spec sheet was not reachable, so the size comes from the product class."

# ------------------------------------------------------------------ kitchen
items += [
 dict(id="oven", name="Frigidaire Gallery double wall oven", category="Kitchen appliance", system="kitchen", room="Kitchen", layer="appliances",
      builder="wall_oven_double", size=[29.87, OVEN_H, 25.19], at=[0.5417, 43.1, OVEN_Z], facing=90,
      cull=[dict(box=[0.5, 41.7, 0.9, 2.9, 44.5, 5.5], materials=["Stainless", "Black Glass", "Appliance Interior"])],
      info=dict(model="Frigidaire Gallery GCWD3067AF, 30 in double electric wall oven with air fry", price=PRICE_PRIVATE,
        specs=[["Size", "29.87 W x 50.75 H x 25.19 D in"], ["Cutout", "28.5 W x 48.875 H x 23.5 D in"], ["Capacity", "10.6 cu ft (5.3 + 5.3)"],
               ["Power", "240 V, 40 A"], ["Features", "Air fry, steam cook, single fan convection with a European element, self clean and steam clean"],
               ["Finish", "Fingerprint resistant stainless steel"]],
        notes=["The owner's pick (11/17/2026), replacing the LG WDEP9423F.",
               f"The oven tower is changed to suit it: the face starts {OVEN_Z * 12:.1f} in above the floor over one drawer, and the doors above start at {OVEN_Z * 12 + OVEN_H + 0.25:.1f} in. "
               "The Carter Lumber drawing shows a 39 in tall opening, so the tower's drawer and door split has to change in the cabinet order. The tower is 33.6 in wide, which leaves about 2.5 in of stile each side of the 28.5 in cutout.",
               "Size and cutout from the Lowe's listing. Confirm against the Frigidaire installation guide before the cabinets are ordered.",
               "The appliance list (11/17/2026) has this as GCWD3067AD. The AD suffix is the black stainless finish; the AF modelled here is the stainless one the list's link points to."],
        links=[["Lowe's product page", "https://www.lowes.com/pd/Frigidaire-30-in-Self-cleaning-Air-Fry-Single-fan-European-Element-Double-Electric-Wall-Oven-Smudge-proof-Stainless-Steel/5013113761"]],
        placement="West wall oven tower, per the cabinet plan.")),
 dict(id="cooktop", name="LG smart induction cooktop", category="Kitchen appliance", system="kitchen", room="Kitchen", layer="appliances",
      builder="cooktop_induction", size=[30.69, 3.69, 21.06], at=[0.74, 47.0, 3.0], facing=90,
      cull=[dict(box=[0.5, 45.4, 3.05, 2.9, 48.6, 3.35], materials=["Black Glass"])],
      info=dict(model="LG CBIH3013BE, 30 in smart induction cooktop, 4 elements, black ceramic glass", price=PRICE_PRIVATE,
        specs=[["Size", "30 11/16 W x 21 1/16 D x 3 11/16 H in"], ["Cutout", "28 1/2 W x 19 5/8 D in, 5 3/4 in deep"],
               ["Elements", "Centre 10 in 2,400 W (4,300 boost), left front 7 in 2,100 W (3,200 boost), left rear and right front 6 in 1,300 W (1,800 boost)"],
               ["Power", "240/208 V, 29.6 A at 240 V"], ["Weight", "35.7 lb"], ["Features", "ThinQ app, touch controls with a boost level on every element"]],
        notes=["From the appliance list (11/17/2026), replacing the KitchenAid KCIT730SBL.",
               "The cutout is 1 in narrower and about 0.8 in shallower than the KitchenAid's (29.5 x 20.44 in), so tell the countertop fabricator. Size, cutout and element ratings are from LG's spec sheet, which does not state a breaker size: confirm that with the installation guide."],
        links=[["LG product page", "https://www.lg.com/us/cooking-appliances/lg-cbih3013be"]],
        placement="West counter run, centred on the cooktop bay in the cabinet plan.")),
 dict(id="fridge", name="Frigidaire Gallery counter depth French door fridge", category="Kitchen appliance", system="kitchen", room="Kitchen", layer="appliances",
      builder="fridge_french_door", size=[36, 70, 30.8], at=[5.25, 35.241, 0], facing=180,
      cull=[dict(box=[3.76, 35.1, 0, 6.74, 37.75, 5.99], materials=["Stainless", "Black Glass", "Appliance Interior", "Brushed Nickel"])],
      info=dict(model="Frigidaire Gallery GRFC2353AF, 36 in counter depth French door, 22.6 cu ft", price=PRICE_PRIVATE,
        specs=[["Size", "36 W x 70 H x 30.8 D in with handles"], ["Depth", "28.5 in without handles, 23.6 in without doors, 42.6 in with a door open 90 degrees (10/21 spec sheet; another version says 43.5)"], ["Clearances", "1 in behind; Frigidaire's top view shows 28 7/8 in deep side panels (1/2 in min) beside a 24 in cabinet and 25 in counter; 3/8 in sides and top in the install guide"], ["Capacity", "22.6 cu ft"],
               ["Doors", "Two French doors over a bottom freezer drawer"], ["Dispenser", "Water and ice in the left door, dual ice maker"],
               ["Finish", "Fingerprint resistant stainless steel"], ["Weight", "334 lb"]],
        notes=["From the appliance list (11/17/2026), replacing the Whirlpool WRFC5036RZ. Size from the Lowe's listing.",
               "The appliance list names the fridge as FRFC2323AS, which is the plain Frigidaire version of this fridge: same 36 x 70 x 30.8 in and 22.6 cu ft, also with a door dispenser. The link on the list points to the Gallery GRFC2353AF, so that is what is modelled. Either one fits the same bay.",
               "The kitchen designer's 11/24/2026 plan: a 36 in opening between 1-1/2 in full height end panels (REP), panels and the over fridge cabinet 24 in deep, counter 25 in deep beside it. The 35.6 in case leaves about 3/16 in a side, under the 3/8 in Frigidaire asks for.",
               "Set 1 in off the wall, the case front is about 24.6 in from the wall, just behind the 25 in counter edge, and the closed doors stand about 4.9 in proud of it (7.2 in with handles).",
               "Door swing: the doors are 4.9 in thick (28.5 less the 23.6 in case), 7.2 in with handles. The 42.6 in open depth fixes the hinge pin 1.2 in further forward than it is in from the door's outer edge, so any hinge puts the open door's hinge edge about 25.8 in from the wall, 0.8 in or more in front of the 25 in counter edge. The owner (11/24/2026, product photos): the pin is more than halfway to the door front, so at least 1.25 in in from the side; then the door at 90 degrees stays within about 1 in of the fridge's side and does not reach the counter until about 170 degrees. No clash.",
               "The kitchen designer draws a 21 in tall cabinet over the fridge with its top at 90 in, so its underside is about 69 in. The fridge is 70 in to the top of the hinges and wants 3/8 in more. The model keeps the cabinet's underside at 72 in until that is settled."],
        links=[["Lowe's product page (GRFC2353AF)", "https://www.lowes.com/pd/Frigidaire-22-6-Cu-Ft-Counter-Depth-French-Door-Refrigerator/5013011561"],
               ["Lowe's product page (FRFC2323AS)", "https://www.lowes.com/pd/Frigidaire-22-6-cu-ft-Counter-depth-French-Door-Refrigerator-with-Ice-Maker-Stainless-Steel-ENERGY-STAR/5013990507"]],
        placement="North kitchen wall, in the panelled fridge bay (the kitchen designer's 11/24/2026 plan: 38.5 to 74.5 in east of the west wall).")),
 dict(id="dishwasher", name="Bosch 500 Series dishwasher", category="Kitchen appliance", system="kitchen", room="Kitchen", layer="appliances",
      builder="dishwasher", size=[23.56, 33.88, 23.75], at=[7.25, 51.375, 0.02], facing=0,
      cull=[dict(box=[6.2, 49.2, 0.3, 8.3, 51.46, 3.0], materials=["Stainless"])],
      info=dict(model="Bosch 500 Series SHP65DM5N, 24 in top control, pocket handle, stainless steel", price=PRICE_PRIVATE,
        specs=[["Size", "23.56 W x 33.88 H x 23.75 D in"], ["Cutout", "24 W x 33.88 H x 24 D in"], ["Noise", "44 dBA"], ["Capacity", "16 place settings"],
               ["Energy", "240 kWh per year"], ["Features", "AutoAir dry, third rack, Zone Wash, Home Connect"]],
        notes=["From the appliance list (11/17/2026). The model number is corrected from SHP65DP5N to SHP65DM5N. The size, energy and capacity figures were not shown on the Lowe's page, so they are carried over from the 500 Series pocket handle spec: confirm them with the Bosch install guide."],
        links=[["Lowe's product page", "https://www.lowes.com/pd/Bosch-500-Series-24-in-Top-Control-Built-In-Pocket-Handle-Dishwasher-in-Stainless-Steel/5016131451"]],
        placement="South counter run, left of the sink, 1 in off the wall so its door lines up with the 24 in deep cabinets.")),
 dict(id="disposal", name="InSinkErator Septic Assist disposal", category="Kitchen appliance", system="plumbing.waste", room="Kitchen", layer="appliances",
      builder="disposal", size=[9, 12.63], at=[9.8, 50.83, 1.245], facing=0,
      info=dict(model="InSinkErator Evolution Septic Assist, 3/4 HP", specs=[["Size", "About 9 in diameter x 12.63 in tall"], ["Power", "120 V"], ["Warranty", "4 years in home"],
               ["Septic", "Bio-Charge enzyme injection for septic systems"]],
        notes=["One retailer (AJ Madison) lists this model as no longer available. Worth checking stock or the current replacement before the plumbing rough-in."],
        placement="Under the kitchen sink, inside the sink base cabinet. Open its doors to see it.")),
 dict(id="beverage", name="Hisense beverage fridge", category="Kitchen appliance", system="kitchen", room="Kitchen", layer="appliances",
      builder="beverage_center", size=[23.4, 33.9, 25.0], at=[11.81, 44.95, 0.02], facing=90,   # 1/8 in off the island back, which it was flush with
      cull=[dict(box=[13.6, 43.95, 0.2, 14.1, 45.95, 3.0], materials=["Stainless", "Black Glass", "Brushed Nickel"])],
      info=dict(model="Hisense HBC164N6SS, 24 in beverage centre", price=PRICE_PRIVATE, specs=[["Size", "23.4 W x 33.9 H x 23.6 D in (21.65 without the door, 25.5 with the handle, 45.8 with the door open 90 degrees; Hisense spec sheet, checked 11/27/2026)"], ["Capacity", "5.4 cu ft, about 164 cans"],
               ["Power", "115 V, 0.8 A"], ["Noise", "39 dB"], ["Install", "Built in or freestanding, reversible door"]],
        notes=["Confirmed against the appliance list (11/17/2026).", "Island bay check 11/27/2026: the bay is 24 in wide and 34 1/2 in to the counter underside, so the 23.4 x 33.9 in case fits with about 5/16 in each side and 5/8 in on top. The spec sheet's 4 in side and top air clearance is for freestanding use; confirm in the install guide that it vents at the front when built in."],
        links=[["Lowe's product page", "https://www.lowes.com/pd/Hisense-23-43-in-W-Smart-140-Can-Capacity-Stainless-Steel-Built-In-Freestanding-Beverage-Refrigerator-with-Glass-Door/5015197291"]],
        placement="Under the island, facing the dining room.")),
]

# ------------------------------------------------------------------ laundry
# The owner, 12/28/2026: the washer can go anywhere, so it stands at its drain, which the 10/10/2026 drone photo shows coming up
# through the slab at x 24.46 (read off the photo, good to about 3 in). It was centred on x 27.45 before.
WASHER_X, WASHER_STUB = 25.0, 24.46
items += [
 dict(id="washer_dryer", name="GE Profile UltraFast Combo washer dryer", category="Laundry appliance", system="laundry", room="Laundry", layer="appliances",
      builder="front_load_laundry", size=[28, 46.7, 32], at=[WASHER_X, round(built_face(22.408, "y", WASHER_X) - 0.048, 4), 0], facing=0, finish="graphite", kind_ring="dark", replaces_nodes=["washer", "dryer"],
      cull=[dict(box=[24.95, 19.7, 0.0, 29.95, 22.45, 3.3], materials=["Enamel White", "Plastic Grey", "Aluminum", "Black Glass", "Glass"])],   # the baked pair, merged into per material meshes
      info=dict(model="GE Profile PFQ97HSPVDS UltraFast Combo, 4.8 cu ft all in one washer dryer, Carbon Graphite", price=PRICE_PRIVATE,
        specs=[["Size", "28 W x 46 7/10 H x 32 D in"], ["Capacity", "4.8 cu ft, washes and dries in one drum"], ["Drying", "Ventless heat pump, no dryer vent"],
               ["Power", "120 V, 11 A, on its own 15 A circuit, outlet within 36 in of the cord entry"],
               ["Water", "Hot and cold valves 36 1/4 in above the floor, drain hose standpipe"], ["Clearance", "0 in sides and top, 1/2 in each side suggested"], ["Weight", "302 lb"]],
        notes=["One combo unit replaces the separate washer and dryer (owner, 11/17/2026). Lowe's lists this listing as model PFQ97HSPVDS.",
               "Size from AJ Madison and the GE spec sheet. It is 7 1/2 in taller than a standard front loader, so check any counter or shelf planned above it."],
        links=[["Lowe's product page", "https://www.lowes.com/pd/GE-Profile-UltraFast-Combo-4-8-cu-ft-Ventless-All-In-One-Washer-Dryer-Combo-Carbon-Graphite/5014255941"]],
        placement="Laundry south wall, just east of the sink, in front of its drain in the slab (owner, 12/28/2026: it can go wherever suits).")),
]

# Laundry sink and linen shelves (owner, 11/20/2026: "a sink and shelves on the west wall", from the original drawings).
# A-11 draws the sink at the west end of the south wall, right against the hall closet, and 3'-0" x 2'-0" B&W cabinets on the
# west wall of the alcove north of that closet (inside x 16.664 to 20.039, y 15.491 to 18.574). The sheet's fixture schedule
# (item 9) names the sink: Steelton 36 in, 16 gauge stainless, one compartment utility sink #522US13621 with a 12 in swing spout
# faucet #190FW812. The owner asked for open shelves of linens there instead of cabinets.
LS_X0, LS_Y0, LS_Y1 = 16.664, built_face(15.491, "y", 18.0), built_face(18.574, "y", 18.0)   # alcove west wall face, north wall face, closet north wall face
SINK_W, SINK_D, SINK_H = 40, 25.5, 44                    # overall, in (Steelton family size for the 36 x 21 x 14 bowl, ASSUMED)
SINK_GAP = 2.5 / 12                                      # stands 2 1/2 in off the wall: supplies and the vent riser go up behind it
SINK_X = built_face(20.039, "x", 21.0) + (SINK_W / 2 + 0.5) / 12   # west leg 1/2 in off the hall closet wall
SINK_BACK = built_face(22.408, "y", 21.0) - SINK_GAP     # laundry south wall face, y 22.408 on A-11 (a 2x6 wall since 11/30/2026)
SUP_Y = built_face(22.408, "y", 21.0) - 1.25 / 12                               # supplies 1 1/4 in off the wall
items += [
 dict(id="laundry_sink", name="Laundry utility sink", category="Plumbing fixture", system="plumbing", room="Laundry", layer="appliances",
      builder="utility_sink", size=[SINK_W, SINK_H, SINK_D], at=[round(SINK_X, 3), round(SINK_BACK, 4), 0], facing=0,
      info=dict(model="Steelton 522US13621 one compartment utility sink, 16 gauge stainless, 36 x 21 x 14 in bowl, with a 12 in swing spout faucet (190FW812)",
        specs=[["Bowl", "36 W x 21 front to back x 14 deep in"], ["Overall", "About 40 W x 25 1/2 D x 44 H in to the top of the 8 in backsplash (ASSUMED from the Steelton family)"],
               ["Rim", "36 in up"], ["Faucet", "8 in centres through the backsplash, 12 in swing spout over the bowl"],
               ["Water", "Hot and cold 1/2 in PEX up through the slab behind the sink, quarter turn stops about 18 in up"],
               ["Drain", "1 1/2 in trap into the 2 in riser in the wall behind the sink, vented up the wall (see Plumbing vents)"]],
        notes=["Drawn on A-11 at the west end of the laundry's south wall, against the hall closet, and named in the plumbing fixture schedule (item 9) "
               "of the sealed set. Added at the owner's request (11/20/2026).",
               "The hot and cold are assumed to come under the slab from the utility room, where the house hot and cold go down into the slab, about 20 ft. "
               "The drain ties into the building drain under the slab. Its riser is in the wall: the 10/10/2026 drone photo of the bare slab shows the stub on the wall line, about 2 in east of the sink's centre.",
               "The washer has its own drain and riser one stud bay further east."],
        links=[["Steelton sink at WebstaurantStore", "https://www.webstaurantstore.com/steelton-36-16-gauge-stainless-steel-one-compartment-commercial-utility-sink-36-x-21-x-14-bowl/522US13621.html"]],
        placement="Laundry south wall at the west end, against the hall closet, where A-11 draws it. The faucet is on the backsplash, so nothing is in the wall the Dyson hangs on.")),
 dict(id="linen_shelves", name="Linen shelves", category="Storage", system="household", room="Laundry", layer="storage",
      builder="linen_shelves", size=[round((LS_Y1 - LS_Y0) * 12 - 1.6, 2), 90, 24], at=[LS_X0 + 0.01, round((LS_Y0 + LS_Y1) / 2, 4), 0], facing=90,
      shelves=[[7, 24, 0.75], [21, 24, 0.75], [37, 24, 1.25], [53, 15, 0.75], [68, 15, 0.75], [83, 15, 0.75]],
      info=dict(model="Open white oak shelves on cleats, wall to wall in the alcove (ASSUMED build)",
        specs=[["Width", "3 ft 1 in, wall to wall"], ["Shelves", "7, 21 and 37 in up at 24 in deep; 53, 68 and 83 in up at 15 in deep"],
               ["Folding shelf", "The 37 in shelf is 1 1/4 in thick and kept clear for folding; the U-11 outlet at 42 in sits just above it"],
               ["Stocked with", "Throws in baskets, folded blankets, bath and hand towels, sheet sets, spare pillows and a comforter, for scale"]],
        notes=["A-11 draws 3'-0\" x 2'-0\" B&W cabinets on this wall. The owner asked for shelves with towels, sheets and blankets instead (11/20/2026).",
               "The upper shelves are shallower so they do not catch your head while you work at the folding shelf."],
        placement="West wall of the laundry's alcove, north of the hall closet, left of the door as you come in from hall 2.")),
]
# ------------------------------------------------------------------ pantry: chest freezer and what is on the shelves
# The owner 11/20/2026: a chest freezer he owns at the back of the pantry, 24.5 in deep x 33 in tall x 21.5 in wide, the lid hinging
# up on a 24.5 in side. Its long side runs along the back (north) wall with the hinge at the wall, so it opens like any chest
# freezer from the aisle. The shelves are in the house (make_house.py); the food on them is in Belongings for scale.
PA = CFG["pantry"]
PX0, PX1, PY0, PY1 = PA["inside"]
FZ_W, FZ_H, FZ_D = PA["freezer_size"]
FZ_BACK = PY0 + PA["freezer_gap_in"] / 12
PL = PA["layouts"][PA["layout"]]
FZ_WHERE = {"right": "Back left corner of the pantry, 1 in off the left wall, front facing the doorway; the shelves are on the right and above it.",
            "u": "Back (north) wall of the pantry, centred between the shelves, front facing the doorway."}[PA["layout"]]
items += [
 dict(id="chest_freezer", name="Chest freezer", category="Kitchen appliance", system="kitchen", room="Pantry", layer="appliances",
      builder="chest_freezer", size=[FZ_W, FZ_H, FZ_D], at=[PL["freezer_x"], round(FZ_BACK, 4), 0], facing=180, lid_open=80,
      info=dict(model="Chest freezer the owner already owns (make and model not recorded yet)",
        specs=[["Size", f"{FZ_W} W x {FZ_H} H x {FZ_D} D in"], ["Lid", "Hinged along the 24.5 in back edge, lifts up toward the wall (E or a tap opens it)"],
               ["Clearance", f"{PA['freezer_gap_in']} in off the back wall for the hinges and the condenser"],
               ["Power", "Plugs into the U-11 outlet on the back wall, 41 3/4 in up at x 3.06"],
               ["Open lid", f"Top edge about {round(FZ_H + FZ_D * 0.985)} in up; the back wall shelves start at 64 in"]],
        notes=["Added at the owner's request (11/20/2026). The look is a generic white chest freezer; send the model number to get its real details."],
        placement=FZ_WHERE)),
 dict(id="pantry_goods", name="Pantry food and supplies", category="Storage", system="household", room="Pantry", layer="storage",
      builder="pantry_goods", size=[1, 1, 1], at=[PX0, PY0, 0], facing=180,
      shelves=[dict(wall=r["wall"], face=round({"W": PX0, "E": PX1, "N": PY0}[r["wall"]], 4), run=r["run"], depth=r["depth"], tops=r["tops"], kinds=r["kinds"])
               for r in PL["shelves"]],
      info=dict(model="Everyday pantry goods, for scale",
        specs=[["Stocked with", "25 lb flour and 20 lb rice bags, a case of water, a potato bin, 5 lb flour and 4 lb sugar bags, canned goods, jars of pasta, beans and grains, cereal and pasta boxes, a stand mixer, paper towels"]],
        notes=["Belongings only: they give the shelves a sense of scale (owner, 11/20/2026)."],
        placement="On the pantry shelves.")),
]

# ------------------------------------------------------------------ garage: the cars and the charger
# Both cars park nose in (facing north). The Model Y takes the east bay: its charge port is at the left rear, so it
# ends up beside the Wall Connector on the pier between the doors. Rear bumpers sit 3 ft inside the doors. ASSUMED.
GA = CFG["garage"]
GX0, GY0, GX1, GY1 = GA["rect"]
G_IN = GY1 - (0.75 + 1.5 + 5.5) / 12 - 0.01         # inside face of the pole barn posts on the south wall (siding, girt, post)
G_FLOOR = -CFG["grade"]["garage_drop_in"] / 12      # garage slab top, 8 in below the house slab (owner 11/22/2026, [grade])
bay = [GX0 + s0 + w / 2 for s0, w in GA["overhead_doors"]]
pier = (GX0 + GA["overhead_doors"][0][0] + GA["overhead_doors"][0][1] + GX0 + GA["overhead_doors"][1][0]) / 2
REAR_Y = G_IN - 3.0
items += [
 dict(id="car_model_y", name="Tesla Model Y", category="Car", system="vehicles", room="Garage", layer="vehicles",
      builder="car", car="model_y", size=[75.6, 63.9, 187.0], at=[round(bay[1], 3), round(REAR_Y, 3), G_FLOOR], facing=0,
      info=dict(model="Tesla Model Y, 2020 to 2024, Solid Black",
        specs=[["Size", "187.0 L x 75.6 W x 63.9 H in (83.8 in wide with mirrors, 77.9 in folded)"], ["Wheelbase", "113.8 in"], ["Track", "64.4 in"],
               ["Ground clearance", "6.6 in"], ["Tyres", "255/45 R19 on 19 in Gemini wheels with aero covers"], ["Charge port", "Left rear"]],
        notes=["The original 2020 to 2024 body (owner, 11/17/2026). Dimensions from the 2023 and 2024 Model Y Long Range listings on evspecifications.com and carexpert.co.nz. The body curves between those numbers are drawn from photos, so they are close but not surveyed.",
               "Parked nose in, in the east bay, so the charge port on the left rear lands about 2 ft from the Wall Connector."],
        placement=f"East garage bay, centred on the door, rear bumper 3 ft inside the door. ASSUMED.")),
 dict(id="car_insight", name="Honda Insight", category="Car", system="vehicles", room="Garage", layer="vehicles",
      builder="car", car="insight", size=[71.6, 55.6, 183.6], at=[round(bay[0], 3), round(REAR_Y, 3), G_FLOOR], facing=0,
      info=dict(model="Honda Insight, 2019 to 2022 hybrid sedan, Touring, Crystal Black Pearl",
        specs=[["Size", "183.6 L x 71.6 W x 55.6 H in"], ["Wheelbase", "106.3 in"], ["Track", "60.9 in front, 61.6 in rear"],
               ["Tyres", "215/50 R17 (Touring; the EX has 215/55 R16)"], ["Curb weight", "3,078 lb (Touring)"]],
        links=[["2022 Insight specifications", "https://www.hondainfocenter.com/2022/Insight/Feature-Guide/Specifications/"]],
        notes=["Dimensions from Honda's 2022 Insight specifications. The trim is ASSUMED to be the Touring, for its 17 in two tone wheels.",
               "The body curves between those numbers are drawn from photos, so they are close but not surveyed."],
        placement="West garage bay, centred on the door, rear bumper 3 ft inside the door. ASSUMED.")),
 dict(id="wall_connector", name="Tesla Universal Wall Connector", category="EV charger", system="electrical.ev", room="Garage", layer="appliances",
      builder="wall_connector", size=[6.1, 13.6, 5.9], at=[round(pier, 3), G_IN, round(G_FLOOR + 1.5, 3)], facing=0,
      info=dict(model="Tesla Universal Wall Connector, NACS handle with a built in J1772 adapter", price=PRICE_PRIVATE,
        specs=[["Size", "13.6 H x 6.1 W x 5.9 D in, about 13 lb"], ["Output", "12 to 48 A at 208 to 240 V, up to 11.5 kW"],
               ["Circuit", "48 A needs a 60 A breaker"], ["Cable", "24 ft"], ["Enclosure", "Type 3R, IP54, indoor or outdoor"], ["Network", "Wi-Fi 2.4 GHz"]],
        links=[["Tesla shop", "https://shop.tesla.com/product/universal-wall-connector"],
               ["Product specifications", "https://energylibrary.tesla.com/docs/Public/Charging/WallConnector/Gen3/Install/UniversalWC/en-us/GUID-4A3BDFAA-7DBB-48CB-852C-BF1473EC4945.html"]],
        notes=["Size, output and cable from Tesla's install manual. The 60 A breaker follows the usual 125 percent rule for a 48 A continuous load; confirm with the electrician.",
               "Tesla's shop notes that a Model Y draws at most 32 A (7.7 kW) from this unit.",
               "Unit face about 3'-7\" to 4'-7\" above the floor. The wall holster and cable hook are ASSUMED accessories."],
        placement="On the post between the two overhead doors, inside the garage south wall.")),
]

# ------------------------------------------------------------------ utility room: geothermal and hot water
# The utility room's walls as traced from A-11 (the room list rounds the south one to 29.03, which is really the powder room side).
UW, UN, US, UE = 0.497, built_face(22.866, "y", 6.0), built_face(28.241, "y", 6.0), built_face(11.664, "x", 25.0)    # inside faces: west, north, south, east
# Geothermal: the five loops come up through the slab in one sleeve at the north wall, about 1-1/2 ft east of the west wall
# (owner, 11/19/2026, measured on site; it was drawn at 2 ft), fan out to the manifolds on the west wall, and the flow center sits further south on the same wall,
# right under the heat pump's water connections in the attic.
CON_X, CON_Y = UW + 1.5, UN + 0.32
MAN_Y, MAN_Z = 24.3, 2.5                           # manifold centre along the wall, and the bottom of its valve legs
MAN_XS, MAN_XR = 0.56 + 2.6 / 12, 0.56 + 5.4 / 12  # supply header on the wall, return header in front of it
MAN_ZS, MAN_ZR = MAN_Z + 26 / 12, MAN_Z + 14 / 12  # header heights
FC_Y, FC_Z = 27.15, 3.0
# Hot water: both tanks stand off the south wall with a 5 in pipe lane behind them. The preheat tank is as far west as it can
# go while leaving 2 ft of working room in front of the flow center (pump swaps, flush hoses, topping up), so the desuperheater
# lines drop down the wall just west of it (owner, 11/18/2026). The water heater is 16 in east of it so the valves, pump and
# mixing valve between the tanks can be reached, and its two ducts rise in the middle of the truss bay over the tank.
WH_X, PH_D = 7.7, 22.0
TANK_Y = US - 0.42 + 2 / 12                        # the tanks' back point (the builders put each tank 2 in in front of it)
PH_X = WH_X - ((24.25 + 4) / 24 + 1.0 + (PH_D + 4) / 24)    # preheat tank to the west, drain pans 12 in apart: a 16 in service gap between the tanks
# Heat pump: on the attic deck with its length north to south. Supply leaves the north end, the water, desuperheater and
# electrical connections are on the south end, the return and filter are on the east side, and the service panels face a
# 2 ft aisle along the west wall (exactly 2 ft from the wall face to the cabinet). Seen from the connection end the return is on the right: a right hand return unit.
HP_X, HP_Y = 4.31, 25.235                          # centre of the unit's east (return) face
HP_Z = DECK + 6.5 / 12                             # on a pad: the EZ-Trap on the condensate drain needs 6-1/2 in of height (GZT manual p.35)
HP_AT = [HP_X, HP_Y, HP_Z]
HP_S, HP_N = HP_Y + 28 / 12, HP_Y - 28 / 12        # south (connection) end and north (supply) end
HP_CX = HP_X - 21.7 / 24                           # centreline of the cabinet
HP_PX = HP_X - 21.7 * 0.3 / 12                     # x of the water connections on the south end
items += [
 dict(id="geo_manifold", name="Geothermal loop manifolds", category="Geothermal", system="geothermal.loop", room="Utility", layer="mechanical",
      builder="pe_manifold", size=[30, 30, 8], at=[0.56, MAN_Y, MAN_Z], facing=90, mirror=True,
      info=dict(model="Geo-Hydro MPE532PS PE manifold set", price=PRICE_PRIVATE,
        specs=[["Mains", "1-1/4 in PE"], ["Circuits", "5 x 3/4 in, each with a 1 in ball valve"], ["Piping", "Reverse return. The supplier's summary has supply and return in separate 4 in sweeps with a 36 in radius"],
               ["Loop entry", "One sleeve through the slab at the north wall, about 1-1/2 ft east of the west wall. The ten pipes fan out from it to the valves"],
               ["Loop field", "5 loops of 3/4 in x 600 ft PE, 103.8 gal system volume"], ["Fluid", "20% propylene glycol (Fernox Alphi-11 with F1 inhibitor)"]],
        notes=["Layout on the wall is ASSUMED. The supplier's summary gives the parts and the piping scheme, not a wall elevation.",
               "Raised so the valves sit about 2-1/2 ft off the floor and the loop pipes have room to bend up from the sleeve for fusing (owner, 11/18/2026; the supplier asked for the same).",
               "Ten 3/4 in PE pipes are 1.05 in across each, so they need about a 6 in sleeve. A 2 in conduit holds one. Shown as one 6 in sleeve until the size in the slab is confirmed."],
        placement="Northwest corner of the utility room, on the west wall (owner, 11/15/2026).")),
 dict(id="flow_center", name="Geo-Flo flow center", category="Geothermal", system="geothermal.loop", room="Utility", layer="mechanical",
      builder="flow_center", size=[13, 22, 11], at=[0.56, FC_Y, FC_Z], facing=90,
      info=dict(model="Geo-Flo GF-1272 NP2, non pressurized, 2 pumps", price=PRICE_PRIVATE,
        specs=[["Pumps", "Two circulators"], ["Connections", "GF-2911 Flo-Link fusion set, 1-1/4 in"], ["Location", "First floor, per the supplier's design summary"]],
        notes=[APPROX, "Service: 2 ft of open floor in front for swapping a pump or hooking up flush hoses, and its fill cap on top is about 5 ft off the floor with nothing over it. "
                      "Geo-Flo gives no clearance numbers; it says only to check the fluid level in the canister, mostly in the first days after a fill. "
                      "OPEN QUESTION for the supplier: a non pressurized flow center normally sits level with or above the heat pump, and here the heat pump is about 9 ft above it.",
               "Kept on the west wall, which is an outside wall, so pump hum does not pass into bedroom 3 behind the north wall. "
                      "It sits under the heat pump's water connections, so the insulated lines go straight up and only cross about 3 ft of attic."],
        placement="Utility room west wall, south of the manifolds. 1-1/4 in insulated pipes run from here straight up through the ceiling to the heat pump.")),
 dict(id="water_heater", name="Heat pump water heater", category="Hot water", system="plumbing.dhw", room="Utility", layer="mechanical",
      builder="hpwh", size=[24.25, 74.2], at=[WH_X, TANK_Y, 0], facing=0, flip=True,
      info=dict(model="Rheem ProTerra 80 gal hybrid with LeakGuard (PROPH80 T2 RH400-SO)", price=PRICE_PRIVATE,
        specs=[["Tank", "80 gal, 87 gal first hour rating"], ["Efficiency", "UEF 4.07"], ["Size", "24-1/4 in diameter x 74-3/16 in tall, 6 in clear above for the filter"],
               ["Power", "240 V, 30 A, 10 AWG"], ["Air", "Intake and exhaust both ducted to the attic, so the solid utility door needs no louvers"],
               ["Fed by", "The 50 gal desuperheater preheat tank next to it"]],
        links=[["Spec sheet", "https://files.rheem.com/blobazrheem/wp-content/uploads/sites/2/Hybrid-Electric-HPWH-with-LeakGuard-Spec-Sheet.pdf"],
               ["US Supply", "https://www.ussupply.com/80-gal-professional-prestige-proterra-hybrid-electric-heat-pump-4-5kw-amp-ef4-07-2047131.html"],
               ["Research doc", "https://claude.ai/artifact/49L6BApM9Yqx434FQv1fWF"]],
        notes=["The owner (11/18/2026): plan for 4 people and err on the big side, keep the utility door solid so the hall stays quiet, use two tanks, and keep a heat pump unit because the house is meant to go off grid.",
               "Sheet U-11 names a Rheem Performance Platinum 50 gal hybrid with a recirculation pump; this is the same family, one size up.",
               "Runner up: A.O. Smith Signature 900 HPS10-80H45DV (45 dBA published, 69 in tall).",
               "Shown with the U-11 details: 2 in drain pan, expansion tank, recirculation pump.", APPROX],
        placement="South wall of the utility room (owner, 11/15/2026), 5 in off the wall so the piping runs behind it. It stands 16 in east of the preheat tank so the valves, the recirculation pump and the mixing valve between the tanks can be reached. Its two ducts rise in one truss bay and come out on the attic deck east of the return plenum.")),
 dict(id="preheat_tank", name="Desuperheater preheat tank", category="Hot water", system="plumbing.dhw", room="Utility", layer="mechanical",
      builder="storage_tank", size=[PH_D, 59.0], at=[PH_X, TANK_Y, 0], facing=0,
      info=dict(model="Rheem Professional Classic 50 gal electric (PROE50 T2 RH95), elements left unwired", price=PRICE_PRIVATE,
        specs=[["Tank", "50 gal, no power: only the geothermal desuperheater heats it"], ["Piping", "Cold supply in, preheated water out to the heat pump water heater's cold inlet"],
               ["Desuperheater", "The geo's built in pump pulls from the bottom drain port and returns through a tee at the cold inlet"],
               ["Bypass", "Valves so the heat pump water heater can run on its own"]],
        links=[["HVACDirect", "https://hvacdirect.com/rheem-professional-classic-electric-water-heater-50-gal-tall-240-vac-4500-watt-proe50-t2-rh95.html"]],
        notes=["Two tanks because a desuperheater works best on cold water, and a heat pump tank also heats from the bottom, so in one tank they compete. "
               "Enertech's install guidance says a preheat tank gets the most out of the desuperheater.",
               "The GeoComfort GZT048J11LM1CCS has hot water code 1: desuperheater with a factory installed pump.",
               "Size is ASSUMED (about 22 in x 59 in for a 50 gal tall tank)."],
        placement="South wall of the utility room, as far west as it can go while leaving 2 ft of working room in front of the flow center. The desuperheater lines come down the wall just west of it.")),
]
# ---- geothermal piping. Loop entry sleeve, the ten loop pipes fanning out to the valve legs, the two mains to the flow
# center, then insulated 1-1/4 in lines straight up through the ceiling and deck and a short way across the attic.
runs.append(dict(id="geo_conduit", name="Loop entry sleeve", category="Geothermal", system="geothermal.loop", dia=6.6, mat="condensate",
    points=[[CON_X, CON_Y, 0.0], [CON_X, CON_Y, 0.5]],
    info=dict(model="PVC sleeve through the slab, shown at 6 in",
              specs=[["Carries", "All five loops: ten 3/4 in PE pipes, 1.05 in across each"], ["Where", "North wall, about 1-1/2 ft east of the west wall (owner, 11/19/2026, as built)"]],
              notes=["Size to confirm. Ten of these pipes need about a 6 in sleeve, five fit in a 4 in, and a 2 in conduit holds only one. "
                     "The supplier's design summary called for two 4 in sweeps, one for the supplies and one for the returns."])))
for k in range(5):
    xc = CON_X + (k - 2) * 0.1                     # legs further south land further east in the sleeve, so no two pipes cross
    for row, (xl, dy, zt, yc) in enumerate([(MAN_XS, 0.0, 1.35, CON_Y - 0.06), (MAN_XR, 1.4 / 12, 0.9, CON_Y + 0.06)]):
        y = MAN_Y + (-12 + 6 * k) / 12 + dy
        runs.append(dict(id=f"geo_loop_{'sr'[row]}{k + 1}", info_of="geo_manifold", dia=1.05, mat="pe",
                         points=[[xl, y, MAN_Z], [xl, y, zt], [xc, y, zt], [xc, yc, zt], [xc, yc, 0.3]]))
FC_N = FC_Y - 6.9 / 12                             # the loop ports on the flow center's north side line up with the two headers
for k, (x, z) in enumerate([(MAN_XS, MAN_ZS), (MAN_XR, MAN_ZR)]):
    runs.append(dict(id=f"geo_main_{k}", info_of="geo_manifold", dia=1.66, mat="pe", points=[[x, MAN_Y + 1.75, z], [x, FC_N, z]]))
GEO_Y = HP_S + 1.23                                # the lines cross the attic just south of the hose kit
FC_PZ, GX = FC_Z + 19.6 / 12, 1.0                  # flow center's top ports; the risers hug the west wall, west of the supply main in the truss bay
for k, (zc, dy, jog) in enumerate([(17.6, 3.2 / 12, []), (5.6, -3.2 / 12, [1.3])]):
    z, y = HP_Z + zc / 12, FC_Y + dy
    runs.append(dict(id=f"geo_riser_{k}", name="Heat pump source piping", category="Geothermal", system="geothermal.loop", dia=2.4, mat="foam",
        info_of=None if k == 0 else "geo_riser_0",
        points=[[1.5, y, FC_PZ], [1.68, y, FC_PZ], [1.68, y, FC_Z + 2.2], [GX, y, FC_Z + 2.2], [GX, y, z]] + [[x, y, z] for x in jog] +
               [[jog[0] if jog else GX, GEO_Y, z], [HP_PX, GEO_Y, z], [HP_PX, HP_S + 0.97, z]],
        info=dict(model="1-1/4 in PE with Aeroflex elastomeric insulation", specs=[["From", "Flow center in the utility room"], ["To", "Heat pump in the attic, through 1 in ball valves and the GF-1366 rubber hose kit"],
                                                                                    ["Length", "About 6 ft up and 5 ft across the attic, each"], ["Beside them", "The desuperheater lines drop through the deck 3 ft away, at the heat pump's connection end"]],
                  notes=["Straight up the west wall from the flow center, through the ceiling and the attic deck, then across to the heat pump's connection end (owner, 11/18/2026). "
                         "The heat pump was turned so its connections sit right above the flow center. Exact route is set on site."])))

# ---- domestic water. Slab penetrations as built (owner, 11/19/2026): the well line comes up at the south wall about 1-1/2 ft
# off the west wall, right below the loop sleeve on the north wall, and the house hot water lines and the drain come up about
# 1 ft further east on the same wall. Those all land in the open corner west of the preheat tank, so the tanks stay put.
# The well line crosses the room overhead to the pressure tank and the filters on the north wall (the south wall is full of
# tanks, and the flow center needs its 2 ft of floor), and treated cold comes back overhead to the preheat tank and the house.
WR = 24.25 / 24                                    # water heater radius, ft
WH_CY, PH_Y = TANK_Y - (WR * 12 + 2) / 12, TANK_Y - (PH_D / 2 + 2) / 12     # tank centres
WCX = WH_X - (WR * 12 + 2.2) / 12                  # the water heater's side connections face the preheat tank
WC_Y, WHOT_Y = WH_CY + 1.6 / 12, WH_CY - 1.6 / 12  # cold in (low) and hot out (high)
WHOT_Z = (74.2 - 15.5 - 4) / 12
PH_TOP = 59.0 / 12 + 3 / 12                        # top of the preheat tank's brass nipples
GAP_X = WCX - 0.03                                 # the vertical pipes in the gap between the tanks
Y_COLD, Y_WALL = US - 0.39, US - 0.19              # cold line behind the preheat tank; hot and recirculation lines on the wall
Z_COLD, Z_HOT, Z_RC, Z_WELL = 7.4, 7.0, 7.2, 7.9   # overhead levels, all under the 9 ft ceiling and clear of a 6 ft 6 in head
WELL_X = UW + 1.5                                  # well line up through the slab, south wall (owner, 11/19/2026)
HL_X = UW + 2.5                                    # house hot water lines and the drain, 1 ft further east (owner, 11/19/2026)
X_HC, X_HH, X_HR = HL_X - 0.22, HL_X - 0.03, HL_X + 0.15                       # house cold, house hot, recirculation back
X_DR, Y_DR = HL_X + 0.3, US - 0.54                 # floor drain, just in front of the lines
HOT, HOT_R = 1.9, 1.5                              # 3/4 in and 1/2 in copper with pipe insulation, outside diameter
# Well water treatment on the north wall, west to east: UV, carbon, sediment, spin down screen, tank tee, pressure tank.
LN = UN + 0.33                                     # pipe lane on the north wall, through the filter heads
HEAD_Z = 4.4                                       # filter heads (ports) about 4-1/2 ft up, easy to reach for cartridge changes
UV_X, CB_X, SD_X, SP_X = 2.78, 3.5, 4.2, 4.8
TT_X = 5.11                                        # tank tee
PT_D, PT_H = 16.0, 62.0                            # pressure tank, in: a slim tall one keeps the walkway past the tanks about 22 in wide
PT_X = 5.95
PT_CY = UN + (1 + PT_D / 2) / 12
UV_Z, UV_H = 2.55, 42.0
# Stick vacuum (owner, 11/19/2026): moved from the utility room to the hall closet off hall 2 (inside x 16.664 to 19.747, y 18.866 to 22.408,
# door on its west side). It hangs on the closet's back (east) wall, straight across from the door.
VAC_WALL, VAC_Y = built_face(19.747, "x", 20.64), 20.64   # back wall inside face, and the dock's centre along it (the door's centre line)
_RVN = CFG["kitchen"]["runs"]["north"]                  # the robot vacuum garage: the fridge wall base marked "roomba" (owner, 12/21/2026)
_RVU = next(u for u in _RVN["units"] if u[2] == "roomba")
RV_U, RV_W = (_RVU[0] + _RVU[1]) / 2, _RVU[1] - _RVU[0]  # bay centre along the wall, and the cabinet's width, ft
RV_BACK = _RVN["back"] + _RVN["facing"] * 0.0625        # face of the bay's 3/4 in back panel
RV_H = 3.0 - 0.125 - 0.5                               # bay: floor to the drawer case (make_house.py roomba)
RV_GAP = _RVN.get("kick_in", 4)                         # floor to the bottom of the bay's doors, in
RV_OZ = 23                                              # outlet centre height, in
def dhw(id, name, dia, mat, points, model, notes, specs=None, info_of=None, system="plumbing.dhw", category="Hot water"):
    r = dict(id=id, name=name, category=category, system=system, dia=dia, mat=mat, points=points)
    if info_of: r["info_of"] = info_of; r.pop("name")
    else: r["info"] = dict(model=model, specs=specs or [], notes=notes)
    runs.append(r)
def well(id, name, dia, mat, points, model=None, notes=None, specs=None, info_of=None):
    dhw(id, name, dia, mat, points, model, notes, specs, info_of, system="plumbing.well", category="Well water")
# well line: up at the south wall, overhead north, along the north wall and down into the tank tee
well("well_line", "Well water line", 1.32, "pe",
     [[WELL_X, Y_WALL, 0.0], [WELL_X, Y_WALL, Z_WELL], [WELL_X, LN + 0.2, Z_WELL], [TT_X + 0.04, LN + 0.2, Z_WELL], [TT_X + 0.04, LN + 0.2, 1.0]],
     "1 in polyethylene from the submersible pump (the well driller)",
     ["Comes up through the slab at the south wall about 1-1/2 ft off the west wall (owner, 11/19/2026). It rises in the corner, crosses the room overhead "
      "at about 8 ft and drops to the tank tee next to the pressure tank, about 17 ft of pipe. Line size is ASSUMED; the well driller's quote says pipe, wire and fittings are included."],
     specs=[["From", "6 in PVC cased well, estimated 100 ft deep, 1/2 HP submersible pump (the well estimate)"], ["To", "Tank tee at the pressure tank"]])
well("well_tank", None, 1.32, "pe", [[TT_X, LN + 0.1, 1.0], [TT_X, LN + 0.1, 0.25], [TT_X, PT_CY, 0.25], [PT_X - 0.45, PT_CY, 0.25]], info_of="well_line")
well("well_to_filters", "Well water to the filters", 1.1, "copper",
     [[TT_X - 0.04, LN, 1.0], [TT_X - 0.04, LN, HEAD_Z], [SP_X, LN, HEAD_Z]],
     "1 in copper or PEX with full port ball valves",
     ["From the tank tee up the wall into the filter row. A bypass around the filters (three valves) is ASSUMED so water keeps flowing during a cartridge change."])
well("well_f1", None, 1.1, "copper", [[SP_X, LN, HEAD_Z], [SD_X, LN, HEAD_Z]], info_of="well_to_filters")
well("well_f2", None, 1.1, "copper", [[SD_X, LN, HEAD_Z], [CB_X, LN, HEAD_Z]], info_of="well_to_filters")
well("well_f3", None, 1.1, "copper", [[CB_X, LN, HEAD_Z], [CB_X - 0.38, LN, HEAD_Z], [CB_X - 0.38, LN, UV_Z + 4.5 / 12], [UV_X + 0.2, LN, UV_Z + 4.5 / 12]], info_of="well_to_filters")
UV_TOP = UV_Z + UV_H / 12
dhw("dhw_cold", "Treated cold water", 1.1, "copper",
    [[UV_X, LN, UV_TOP - 0.1], [UV_X, LN, Z_COLD], [UV_X, Y_COLD, Z_COLD], [PH_X - 0.3, Y_COLD, Z_COLD], [PH_X - 0.3, PH_Y, Z_COLD], [PH_X - 0.3, PH_Y, PH_TOP]],
    "3/4 in copper", ["Out of the UV sterilizer, up and back across the room overhead to the south wall. One branch goes down through the slab as the house cold supply, "
                      "the other drops into the preheat tank's cold inlet. The desuperheater return tees into that drop. Valves ASSUMED."],
    specs=[["Valves", "Shutoff after the UV, shutoff and union at the preheat tank"], ["Expansion tank", "Hangs from a short stub near the north wall, as U-11 shows"]])
dhw("dhw_cold_house", "Cold water to the house", 1.1, "copper", [[UV_X, Y_COLD, Z_COLD], [X_HC, Y_COLD, Z_COLD], [X_HC, Y_COLD, 0.0]],
    "3/4 in copper to PEX under the slab",
    ["Drops through the slab with the hot lines, about 2-1/2 ft off the west wall. ASSUMED: the owner said the hot water lines and the drain come up there; the house cold is "
     "drawn with them until the plumber confirms where it goes."])
dhw("dhw_cold_stub", None, 1.1, "copper", [[UV_X, LN, 6.75], [UV_X + 0.75, LN, 6.75]], None, None, info_of="dhw_cold")
dhw("dhw_preheat", "Preheated water to the heat pump water heater", HOT, "foam",
    [[PH_X + 0.3, PH_Y, PH_TOP], [PH_X + 0.3, PH_Y, 5.5], [GAP_X, WC_Y, 5.5], [GAP_X, WC_Y, 0.75], [WCX, WC_Y, 0.75]],
    "3/4 in copper, insulated", ["Preheat tank hot outlet, across the gap between the tanks and down to the heat pump water heater's low side cold inlet, about 6 ft of pipe. "
                                 "The recirculation return tees in near the bottom. Bypass valves so either tank can be isolated are ASSUMED."])
dhw("dhw_hot", "Hot water to the house", HOT, "foam",
    [[WCX, WHOT_Y, WHOT_Z], [GAP_X, WHOT_Y, WHOT_Z], [GAP_X, WHOT_Y, Z_HOT], [GAP_X, Y_COLD - 0.15, Z_HOT], [X_HH, Y_COLD - 0.15, Z_HOT], [X_HH, Y_WALL, Z_HOT], [X_HH, Y_WALL, 0.0]],
    "3/4 in copper, insulated, to PEX under the slab",
    ["Heat pump water heater high side hot outlet, up through the thermostatic mixing valve, west above the preheat tank and down through the slab "
     "about 2-1/2 ft off the west wall (owner, 11/19/2026), where the lines to the rest of the house run."])
X_RC = PH_X + 0.76                                 # between the desuperheater drop and the gap between the tanks
dhw("dhw_recirc", "Hot water recirculation return", HOT_R, "foam",
    [[X_HR, Y_WALL, 0.0], [X_HR, Y_WALL, Z_RC], [X_HR, Y_COLD - 0.3, Z_RC], [X_RC, Y_COLD - 0.3, Z_RC], [X_RC, Y_WALL, Z_RC], [X_RC, Y_WALL, 1.2], [GAP_X, Y_WALL, 1.2], [GAP_X, WC_Y, 1.2]],
    "1/2 in copper, insulated", ["Return from the far end of the hot main (U-11 shows a recirculation pump). Comes up through the slab next to the hot line, crosses above the preheat tank, "
                                 "comes down the south wall between the two tanks through the pump at chest height, and tees into the water heater's cold inlet pipe. "
                                 "Which of the lines in the slab is the return is ASSUMED. A check valve and a timer or demand control are ASSUMED.",
                                 "Insulated like the hot line: a recirculation loop is hot whenever it runs, so bare pipe would give that heat away all day."])
# Pan drains (owner, 11/19/2026: the drain is a floor drain for the water heater's pan). Both tanks' pans drain to it and end
# an inch above the grate so there is an air gap. The water heater's line runs behind the preheat tank, under the desuperheater pipe.
PAN_Z = 0.1
WH_PAN = WH_X - (WR * 12 + 2) / 12
dhw("pan_drain_wh", "Drain pan lines", 1.32, "pvc",
    [[WH_PAN + 0.02, WH_CY + 0.3, PAN_Z], [WH_PAN - 0.1, WH_CY + 0.3, PAN_Z], [WH_PAN - 0.1, US - 0.12, PAN_Z], [X_DR + 0.1, US - 0.12, PAN_Z], [X_DR + 0.1, Y_DR, PAN_Z], [X_DR + 0.06, Y_DR, PAN_Z + 0.04]],
    "1 in PVC from each tank's drain pan",
    ["The water heater's pan drains behind the preheat tank to the floor drain, about 6 ft. The preheat tank's pan drains straight to it. Both end above the grate for an air gap. "
     "The relief valves (T&P) on both tanks can discharge here too. Route ASSUMED."])
dhw("pan_drain_ph", None, 1.32, "pvc", [[PH_X - 0.83, PH_Y + 0.62, PAN_Z], [X_DR - 0.12, PH_Y + 0.62, PAN_Z], [X_DR - 0.12, Y_DR, PAN_Z + 0.04]], None, None, info_of="pan_drain_wh")
items += [
 dict(id="recirc_pump", name="Hot water recirculation pump", category="Hot water", system="plumbing.dhw", room="Utility", layer="mechanical",
      builder="circ_pump", size=[5, 5, 5], at=[X_RC, Y_WALL, 3.9], facing=90,
      info=dict(model="Small inline circulator, bronze or stainless body (U-11)", specs=[["On", "The recirculation return where it comes down the south wall, about 4 ft off the floor"]],
                notes=["Model not picked. A timer or a push button demand control keeps it from running all day.", APPROX])),
 dict(id="expansion_tank", name="Thermal expansion tank", category="Hot water", system="plumbing.dhw", room="Utility", layer="mechanical",
      builder="expansion_tank", size=[8, 11], at=[UV_X + 0.75, LN, 6.75], facing=180,
      info=dict(model="2 gal potable thermal expansion tank (U-11 detail)", specs=[["On", "The treated cold line, after the main shutoff and any check valve"]], notes=[APPROX])),
 dict(id="mixing_valve", name="Thermostatic mixing valve", category="Hot water", system="plumbing.dhw", room="Utility", layer="mechanical",
      builder="mixing_valve", size=[3, 3, 3], at=[GAP_X, WHOT_Y, 6.3], facing=0,
      info=dict(model="3/4 in thermostatic mixing valve", specs=[["Why", "Lets both tanks store water hotter for more capacity while the taps get a safe 120 F"]],
                notes=["Its cold side tees off the cold line; that small tee is not drawn.", APPROX])),
 dict(id="floor_drain", name="Floor drain", category="Hot water", system="plumbing.drain", room="Utility", layer="mechanical",
      builder="floor_drain", size=[6, 0.5, 6], at=[X_DR, Y_DR + 0.25, 0], facing=0,
      info=dict(model="Floor drain with a round grate, about 4 in", specs=[["Where", "South wall, about 2-1/2 ft off the west wall, beside the house hot lines (owner, 11/19/2026)"],
                                                                         ["Takes", "Both tanks' drain pans and relief valves, the spin down flush, a softener's backwash if one goes in"]],
                notes=["The owner (11/19/2026): the drain line coming up here will become a floor drain and pan drain for the water heater. Trap primer, size and exact spot are the plumber's.", APPROX])),
 # ---- well water: pressure tank and treatment, north wall
 dict(id="pressure_tank", name="Well pressure tank", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="pressure_tank", size=[PT_D, PT_H], at=[PT_X, UN + 0.02, 0], facing=180,
      info=dict(model="Slim diaphragm well tank, about 44 gal (generic tall model)", price=PRICE_PRIVATE,
        specs=[["Pump", "1/2 HP submersible with a pressure switch (the well estimate)"], ["Size", "About 16 in across and 62 in tall"],
               ["Pressure", "Usually a 40/60 PSI switch with the tank pre-charged to 38 PSI"], ["Connection", "1 in at the bottom, through the tank tee"]],
        links=[],
        notes=["The well driller's approved estimate lists a 1/2 HP submersible pump system 'including a pressure tank, pipe, wire, fittings, ditch digging and labor' but not the tank model or size. "
               "The size here is ASSUMED: a 44 gal tank is a common match for a 1/2 HP pump and gives about 12 gal between pump starts. "
               "A slim, tall tank was picked over the usual 22 in one so the walkway past the water tanks stays about 22 in wide (owner, 11/19/2026: slimmer is fine, there is height to use). "
               "The quote also offered a 1 HP constant pressure system as an alternate; the approved one has the 1/2 HP system.",
               "Well (same estimate): 6 in PVC casing, estimated 100 ft.", APPROX],
        placement="North wall of the utility room, east of the filters. The pump is down the well, so the only noise here is the pressure switch clicking.")),
 dict(id="tank_tee", name="Tank tee and pressure switch", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="tank_tee", size=[10, 4, 3], at=[TT_X, LN + 0.1, 1.0], facing=180,
      info=dict(model="1 in brass tank tee with pressure switch, gauge, relief valve and drain", specs=[["Switch", "40/60 PSI, ASSUMED"]],
                notes=["Part of the well driller's pump system. Layout ASSUMED.", APPROX])),
 dict(id="spin_down", name="Spin down sediment screen", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="spin_down", size=[6, 13, 6], at=[SP_X, UN, HEAD_Z - 11.5 / 12], facing=180,
      info=dict(model="Flushable spin down screen, 1 in, about 100 micron (generic)", specs=[["Service", "Open the flush valve at the bottom to rinse sand out, no cartridge"]],
                notes=["Not in the well driller's quote. The whole filter row is a placeholder until the water test comes back (owner, 11/19/2026: approximate is fine).", APPROX])),
 dict(id="filter_sediment", name="Sediment filter", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="big_blue", size=[8, 25, 9], at=[SD_X, UN, HEAD_Z - 23.3 / 12], facing=180,
      info=dict(model="20 in x 4.5 in whole house housing, 5 micron pleated sediment cartridge (generic)", specs=[["Flow", "About 15 to 20 gpm"], ["Cartridge", "Change every 3 to 6 months"]],
                notes=["Generic placeholder, not in the well driller's quote.", APPROX])),
 dict(id="filter_carbon", name="Carbon filter", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="big_blue", size=[8, 25, 9], at=[CB_X, UN, HEAD_Z - 23.3 / 12], facing=180, sump="grey",
      info=dict(model="20 in x 4.5 in whole house housing, carbon block cartridge (generic)", specs=[["Takes out", "Taste, odor and some chemicals"], ["Cartridge", "Change every 6 to 12 months"]],
                notes=["Generic placeholder. If the water test shows iron or sulfur, an iron filter or a softener usually goes here instead, and those need floor space and the drain.", APPROX])),
 dict(id="uv_sterilizer", name="UV sterilizer", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="uv_system", size=[8, UV_H, 6], at=[UV_X, UN, UV_Z], facing=180,
      info=dict(model="Whole house UV sterilizer, about 12 gpm (Viqua VH410 class, generic)", specs=[["Power", "120 V outlet nearby"], ["Lamp", "Change once a year"], ["Order", "Last, after the filters, so the water it sees is clear"]],
                notes=["Generic placeholder, not in the well driller's quote. Common on private wells to kill bacteria; the county may want a bacteria test either way.", APPROX])),
 dict(id="softener_space", name="Water softener (space reserved)", category="Well water", system="plumbing.well", room="Utility", layer="mechanical",
      builder="softener_cabinet", size=[14, 44, 17.5], at=[UE - 0.66, US - 0.02, 0], facing=0,   # 0.66: at 0.62 it ran 3/8 in under the utility door casing (clash_audit 11/27/2026)
      info=dict(model="Space for a cabinet softener, about 14 W x 17-1/2 D x 44 H in (generic, not decided)",
        specs=[["Status", "Not decided. Space kept so one can go in later (owner, 11/19/2026)"], ["Needs", "120 V outlet, the floor drain for backwash (about 8 ft of 1/2 in tubing), and the treated cold line"],
               ["Would sit", "After the filters, before the preheat tank, with a bypass valve"]],
        notes=["Southeast corner, south of the hall door, so the door still opens fully. A cabinet unit (resin and salt in one box) fits; a twin tank one does not.",
               "Whether it is needed depends on the water test (hardness and iron). Piping to it is not drawn.", APPROX])),
 # ---- robot vacuum garage (owner, 12/21/2026): the base under the coffee counter (fridge wall, under the glass mug upper) is an open bay
 # with a drawer over it. The owner's Roborock S7+ dock stands against the bay's back panel with the robot backed onto its ramp.
 dict(id="robot_vacuum", name="Roborock S7+ on its auto empty dock", category="Cleaning", system="household", room="Kitchen", layer="appliances",
      builder="robot_vacuum", size=[11.8, 15.0, 18.5], at=[RV_U, RV_BACK + 0.005, 0], facing=180,
      info=dict(model="Roborock S7+ robot vacuum and sonic mop with its auto empty dock (the owner's current robot, 12/21/2026). The owner may replace it later but wants a self emptying dock either way",
        specs=[["Dock", "About 11.8 W x 18.5 D (with the ramp) x 15 H in (300 x 470 x 380 mm, owner reported figures; Roborock does not publish them)"],
               ["Robot", "13.9 in across, 3.8 in tall to the top of the laser turret"],
               ["Bay", f"About {RV_W * 12 - 1.5:.1f} in wide x {RV_H * 12:.1f} in tall inside behind a pair of butt doors (they meet in the middle, no centre post), with no toe kick and no cabinet bottom. The robot drives in and out under the closed doors, the full width of the bay"],
               ["Power", f"One 120 V duplex outlet on the bay's back panel, {RV_OZ} in up, just east of the dock (above the dock's top, so the plug is easy to reach)"],
               ["Fit", f"The robot is 3.8 in tall to its laser turret and the doors' bottoms are {RV_GAP} in off the floor, so it passes under the closed doors with about {RV_GAP - 3.8:.1f} in to spare. Parked, its bumper is about 3 in behind the doors' faces. Open the doors to lift the dock's lid and change the bag."]],
        notes=["Owner 12/21/2026: the cabinet under the coffee service counter becomes a robot vacuum station with an outlet. It replaces the drawer over two doors base there; the top drawer stays.",
               "Roborock's manual asks for 0.5 m clear each side, 1.5 m in front and 1 m above the dock. Here the robot has to find the dock through the 5 in gap under the doors, so docking is a known risk: test it before the cabinet is ordered (cardboard box, 25 in wide, open 5 in up from the floor). Fallback: a Home Assistant door opener.",
               "A replacement robot's dock may be bigger (mop washing docks are often 17 in wide and 18 to 20 in tall). The bay fits most self emptying docks; check before buying."],
        placement="Fridge wall, the 27 in base at the east end of the coffee counter, under the glass door mug upper. The robot drives out under the closed doors into the kitchen aisle toward the island.")),
 # ---- cleaning (owner, 11/19/2026): the stick vacuum lives in the hall closet on its wall charging dock
 dict(id="stick_vacuum", name="Dyson V8 stick vacuum on its wall dock", category="Cleaning", system="household", room="Hall closet", layer="appliances",
      builder="stick_vacuum", size=[9.8, 49.1, 8.8], at=[VAC_WALL - 0.01, VAC_Y, 0], facing=270,
      info=dict(model="Dyson V8 cordless stick vacuum (clear bin, long wand) with its wall docking station and charger",
        specs=[["Size", "About 9.8 W x 49 H x 8.8 D in hanging on the dock, floor head about 1 in off the floor"],
               ["Dock", "Screws to the wall with its top about 4 ft up, charges the vacuum while it hangs and holds two tools"],
               ["Power", "One 120 V duplex outlet about 18 in up, just north of the vacuum, for the charger"],
               ["Run time", "Up to about 40 min on low, roughly 5 h to recharge"]],
        notes=["Placeholder for where the vacuum is kept (owner, 11/19/2026). Exact V8 variant not picked, so the size is from the V8 class.",
               "The charger outlet is not on the architect's U-11: it is in the Electrical layer as an added outlet, so tell the electrician it is wanted here. U-11 shows no outlet in this closet.", APPROX],
        placement="Hall closet off hall 2, on the back (east) wall straight across from the door (owner, 11/19/2026: moved here from the utility room). It sticks out about 9 in into the 3 ft deep closet, which leaves about 2 ft 3 in in front of it.")),
 dict(id="ro_system", name="Reverse osmosis drinking water", category="Kitchen appliance", system="plumbing.well", room="Kitchen", layer="appliances",
      builder="ro_unit", size=[5.7, 18, 17.6], at=[10.85, 51.42, 0.395], facing=0,
      info=dict(model="Tankless under sink reverse osmosis with its own faucet (generic, Waterdrop G3 class)",
        specs=[["Size", "About 5.7 W x 18 H x 17.6 D in, stands beside the disposal"], ["Needs", "Cold line tee, a drain saddle on the sink drain, and an outlet for the pump"],
               ["Faucet", "Small RO faucet in a hole beside the main faucet"]],
        notes=["Under the kitchen sink rather than whole house: the utility room has no room left, and you only need RO water for drinking and cooking (owner, 11/19/2026: under the sink is fine).",
               "Not picked yet.", APPROX],
        placement="Inside the sink base, right side, behind the right door.")),
]
# Laundry sink water and drain (see laundry_sink). Everything rises out of the slab in the 2 1/2 in gap behind the sink, so
# nothing goes in the wall the hall closet's Dyson hangs on, and no pipe runs inside a wall.
SH_X, SC_X, FAU_Z = SINK_X + 4 / 12, SINK_X - 4 / 12, 40.5 / 12           # hot on the left as you face it (east), cold on the right, faucet shanks
TRAP_Y = SINK_BACK - 13 / 12                                               # under the bowl's drain
dhw("sink_hot", "Laundry sink supplies", 0.625, "pex_hot", [[round(SH_X, 3), round(SUP_Y, 4), 0], [round(SH_X, 3), round(SUP_Y, 4), FAU_Z]],
    "1/2 in PEX, hot (red) and cold (blue)", ["Up through the slab behind the sink to quarter turn stops about 18 in up, then to the faucet shanks. "
    "Assumed to run under the slab from the utility room, where the house hot and cold go down, about 20 ft."],
    system="plumbing.laundry", category="Laundry sink plumbing")
dhw("sink_cold", None, 0.625, "pex_cold", [[round(SC_X, 3), round(SUP_Y, 4), 0], [round(SC_X, 3), round(SUP_Y, 4), FAU_Z]], None, None,
    info_of="sink_hot", system="plumbing.laundry", category="Laundry sink plumbing")
dhw("sink_trap", "Laundry sink drain", 1.9, "pvc",
    [[round(SINK_X, 3), round(TRAP_Y, 4), 17 / 12], [round(SINK_X, 3), round(TRAP_Y, 4), 1.0], [round(SINK_X, 3), round(TRAP_Y + 0.13, 4), 0.9],
     [round(SINK_X, 3), round(TRAP_Y + 0.28, 4), 1.0], [round(SINK_X, 3), round(TRAP_Y + 0.28, 4), 1.16], [round(SINK_X, 3), round(SINK_BACK, 4), 1.14]],
    "1 1/2 in PVC P trap and trap arm", ["The tailpiece drops into a 1 1/2 in P trap and the trap arm runs back into the wall, to the 2 in riser that comes up "
    "out of the slab there. The same riser carries on up the wall as the vent (see Laundry vent)."],
    system="plumbing.laundry", category="Laundry sink plumbing")
runs.append(dict(id="sink_arm", info_of="sink_trap", dia=1.9, mat="pvc", in_wall=True, system="plumbing.laundry", category="Laundry sink plumbing",
    points=[[round(SINK_X, 3), round(SINK_BACK, 4), 1.14], [21.97, 22.637, 1.12]]))

# Desuperheater (owner, 11/18/2026). The preheat tank stands just east of the heat pump's hot water connections, so the two
# insulated 3/4 in lines step sideways off the ports and drop straight through the deck into the lane behind the tank.
# One goes to the tank's drain port (water to the geo), the other tees into the cold drop above the tank (water back).
DSH_Y = US - 0.24
PH_DRAIN = [PH_X + (PH_D / 2 + 1.7) / 12, TANK_Y - (PH_D / 2 + 2 - 4.8) / 12, 5.4 / 12]
for k in range(2):
    z = HP_Z + (9.6, 13.6)[k] / 12
    x = HP_PX + (-0.27, 0.27)[k]
    start = [[HP_PX, HP_S + 0.07, z], [HP_PX, HP_S + 0.18, z], [x, HP_S + 0.18, z], [x, DSH_Y, z]]
    if k == 0: pts = start + [[x, DSH_Y, PH_DRAIN[2]], [PH_DRAIN[0], DSH_Y, PH_DRAIN[2]], PH_DRAIN]
    else: pts = start + [[x, DSH_Y, 6.15], [PH_X - 0.3, DSH_Y, 6.15], [PH_X - 0.3, PH_Y, 6.15]]
    runs.append(dict(id=f"dsh_{k}", name="Desuperheater lines", category="Hot water", system="plumbing.dhw", dia=1.6, mat="foam",
        info_of=None if k == 0 else "dsh_0", points=pts,
        info=dict(model="3/4 in copper or PEX with pipe insulation, to and from the geo's built in desuperheater pump",
                  specs=[["Supply to the geo", "From the preheat tank's bottom drain port"], ["Return from the geo", "Tees into the cold drop just above the preheat tank"],
                         ["Length", "About 5 ft and 10 ft: straight down from the heat pump's connections to the tank"]],
                  notes=["The lines drop straight through the attic deck from the heat pump's hot water connections and down the wall just west of the preheat tank (owner, 11/18/2026). "
                         "Service parts from the GZT manual (p.39): a shutoff valve on each line at the tank, an air vent at the high point, which here is at the heat pump in the attic, "
                         "and drain valves for flushing and purging the circuit. Copper only, 5/8 in OD or larger, 50 ft at most, 3/8 in wall insulation. "
                         "Route is ASSUMED. Line size and the maximum run come from the GZT installation manual."])))

# ------------------------------------------------------------------ attic: heat pump, ERV
# ERV (12/3/2026, owner): the TOP PORT model, B210E75RT. Broan puts both inlets on one side of the unit and both outlets on the other
# (stale air from building and fresh air from outdoors on the control box side; fresh air to building and stale air to outdoors opposite),
# with the outdoor pair nearest the access door. With side ports that made one duct wrap around the unit and two cross. With the ports
# on top each duct rises and turns its own way.
# Turned a quarter turn (owner, 12/3/2026): control box west, access door SOUTH (13 in needed, about 14-1/2 in to the makeup air run).
# That puts the two house ports on the north side, facing the heat pump and trunk, and the two outdoor ports on the south side:
# the stale air main and the fresh air duct run north side by side with no crossing, and the intake reaches its hood without
# passing under the exhaust along the wall. Port positions from the maker's submittal sheet.
ERV_W = 2.70                                      # its west (control box) face; the box sticks out 3 in more
ERV_GAP = 30.5 / 12                               # clear in front of the heat pump's controls end: a full 30 in for the code's service space (owner, 12/30/2026; was 2 ft, the maker's manual p.17)
ERV_YC = HP_S + ERV_GAP + 10.5 / 12               # its centre
ERV_N, ERV_S = ERV_YC - 10.5 / 12, ERV_YC + 10.5 / 12
ERV_BOT = DECK + 4 / 12                           # underside, hung just clear of the deck
ERV_TOP = ERV_BOT + 21.7 / 12                     # top of the four 6 in ports
ERV_Z = DECK + 3.5                                # centre of the stale air main where it crosses over the heat pump (about 10 in over the cabinet)
ERV_Z2 = ERV_Z + 0.9                              # the fresh air duct, beside it and higher, so the 4 in branches from the east pass under
ERV_Z3 = DECK + 5.1                               # the exhaust to outdoors, which passes over the intake port on its way west
ERV_PORTS = [[4.87, 4.31, "exhaust"], [6.625, 17.69, "fresh"], [-3.25, 6.06, "outdoor"], [-3.25, 15.81, "outdoor"]]   # local: right of the door centre line, from the control box side
ERV_P1, ERV_P2, ERV_P4, ERV_P3 = [(ERV_W + q[1] / 12, ERV_YC - q[0] / 12) for q in ERV_PORTS]   # stale from building NW, fresh to building NE, outdoor in SW, exhaust out SE
ERV_XF, ERV_XS = HP_CX + 0.415, ERV_P1[0]         # east half of the trunk top (fresh air tie in), and the line of the stale air main (west half)
items += [
 dict(id="heat_pump", name="Geothermal heat pump", category="HVAC", system="hvac.air", room="Attic", layer="mechanical",
      builder="geo_horizontal", size=[21.7, 21.2, 56], at=HP_AT, facing=270, mirror=True,
      info=dict(model="GeoComfort GZT048, 4 ton two stage, horizontal, shown with a right hand return", price=PRICE_PRIVATE,
        specs=[["Cabinet", "21.7 W x 21.2 H x 56.0 L in"], ["Supply opening", "11.6 x 12.5 in"], ["Full load", "48,700 Btuh cooling at EER 17.3, 36,900 Btuh heating at COP 3.6"],
               ["Part load", "38,000 Btuh at EER 24.4, 29,300 Btuh at COP 4.1"], ["Airflow", "1,368 CFM design (M-10)"], ["Load", "Manual J: 35,394 Btuh heating, 41,028 Btuh cooling"],
               ["With it", "AXCH151MB 15 kW heater, AFR1836A filter rack, two MERV 13 18 x 36 filters, EZ-Trap, Sensi Touch thermostat"]],
        notes=["The architect's plan names a ClimateMaster Tranquility 30 as the basis of design and assumes a downflow unit. This is the unit the supplier quoted and the owner sent the architect on 8/14/2026.",
               "Ordered 11/25/2026 as the right hand return version (the first quote was a left hand return): standing at the water connection end, the return and filter are on the right. "
               "The supplier confirms the discharge can be changed in the field, out the end or out the side opposite the return. This layout uses the end.",
               "Service access from the GZT manual (p.17): 2 ft clear in front of the controls and compressor panel, which is the south (connection) end; 2 ft beside the blower door, "
               "which with end discharge is on the west side at the north end; working room for the reversing valve and heat exchanger on the west side and for the TXV and filter drier "
               "on the east side, both near the south end. The west aisle is 2 ft, the return plenum stops at the coil so the TXV corner is open, and the insulated ERV exhaust duct runs along the west wall "
               "about 4-1/2 ft above the deck, so the aisle is clear below that. The ERV hangs 2 ft 6 in south of the controls end, for the 30 x 30 in service space the residential code asks for at the control side (owner, 12/30/2026). The geothermal hoses have to come out of that end; keep them close to the cabinet.",
               "Condensate goes to the washer drain in the laundry south wall (owner, 12/3/2026, drawn 12/6/2026). No gravity route reaches it, so a mini condensate pump beside the EZ-Trap lifts it into a 3/8 in tube clipped to the west wall and the attic ceiling, over to the laundry's south wall and down inside it to a washer outlet box (see condensate_pump). The drain is at the north end, the EZ-Trap needs 6-1/2 in of height so the unit sits on a 6-1/2 in pad, and the unit tilts 1/4 to 1/2 in toward the drain (p.19, p.35). "
               "Over a finished ceiling a secondary drain pan under the unit is the usual code answer; the manual shows it as optional.",
               "Turned 90 degrees (owner, 11/18/2026): supply out the north end toward the trunk, water and desuperheater connections on the south end right above the flow center, "
               "return and filter on the east side, service panels facing a 2 ft aisle along the west wall."],
        placement="On the attic deck over the utility room, where the architect drew HP-01, lengthwise north to south.")),
 dict(id="erv", name="Energy recovery ventilator", category="HVAC", system="hvac.ventilation", room="Attic", layer="mechanical",
      builder="erv_top", size=[21.0, 19.5, 21.875], at=[ERV_W, ERV_YC, ERV_BOT], facing=90, hang=round((CFG["roof"]["north_wall_height"] + (ERV_N + 0.9) * CFG["roof"]["north_pitch"] / 12 - 0.9 - (ERV_BOT + 19.5 / 12)) * 12, 1),
      ports=ERV_PORTS,
      info=dict(model="Broan AI Series 210 ERV, top ports (B210E75RT). Replaces the Panasonic Intelli-Balance 100 that is ERV-01 on M-10", price=PRICE_PRIVATE,
        specs=[["Airflow", "65 to 210 CFM, self balancing. Low all the time, boost from a bathroom timer"], ["Size", "About 21.9 x 21 x 21.7 in with its ports, 47 lb, four 6 in ports on top"],
               ["Ducts", "Intake through the west wall by the pantry (shared 12 in hood with the range hood makeup air), exhaust through the west wall about 11 ft further north, both 8 in"],
               ["Stale air from", "Exhaust valves in bath 1 (one over the shower, one in the toilet room), bath 2 and the powder room: 20 CFM each all the time. On boost the unit's 210 CFM is shared: 20 to the litter box and roughly 45 to 50 to each of the four bath valves, so about 95 from the master bath. Plus 20 CFM from the litter box in the utility room"],
               ["Fresh air to", "The top of the supply trunk just past the plenum, so it reaches every room through the supply registers"], ["Mounting", "Hung level on its chains, its underside about 4 in above the deck, control box west, access door facing south"],
               ["Controls", "Runs continuously on low; a 20/40/60 minute wall control (Broan VBATHW) in each bathroom boosts it; blower interlock wire to the heat pump"]],
        links=[["Broan B210E75RT", "https://broan-nutone.com/en-us/product/freshairsystems/b210e75rt"]],
        notes=["The owner, 11/19/2026: a larger ERV so the bathrooms need no fans of their own. This one unit does all the bath exhaust; the two shower fans, their ducts and their wall hoods are gone. "
               "Alternatives: Panasonic Intelli-Balance 200, RenewAire EV Premium L (30 to 280 CFM).", APPROX,
               "What to expect: an ERV core hands some moisture back to the incoming air, so it clears a steamy mirror slower than a fan blowing straight outdoors, and boost pulls from all three "
               "bathrooms at once. If the bath 1 wet room proves too steamy, a fan on its own duct to the east wall can still be added there. The unit has to run all the time so damp air does not sit in the ducts. "
               "PORTS (from the maker's installation manual and submittal sheet, 12/3/2026): seen from the access door, the two ports on the left pull air IN "
               "(stale air from building at the back, fresh air from outdoors at the front) and the two on the right push air OUT (fresh air to building at the back, "
               "stale air to outdoors at the front). Each port is labelled on the unit; connect by the labels. The owner switched to the top port model on 12/3/2026 "
               "because the side port model has one house duct and one outdoor duct on each end, which tangled the ducts in this spot. Install type T-3 in the maker's manual. "
               "Turned a quarter turn the same day so the two house ports face the heat pump and the two outdoor ports face south: the house ducts run side by side and nothing crosses along the wall.",
               "The bathrooms exhaust through this unit instead of separate fans (owner, 11/17/2026). The code allows it because the ERV sends that air outdoors; "
               "it has to run continuously at 20 CFM or more per bathroom (Ohio 4101:8-15-01, table 1505.4.4), so no bath fan is required.",
               "Fresh air goes into the supply plenum, not the attic (owner, 11/18/2026). ERV makers' instructions say the furnace blower should run whenever the ERV runs when it is tied into "
               "the ductwork, and Building Science Corp. calls for an interlock and a motorized damper on a supply side connection. The heat pump's ECM blower can idle at low speed for this. "
               "The architect should confirm the ERV can push against the supply plenum's pressure; the fallback is the return plenum, which the code also counts as supply ventilation (IRC M1505.4.1).",
               "One fan pulls from all three bathrooms, so the whole exhaust duct is under suction and air cannot be pushed from one bathroom into another. Backdraft dampers are for "
               "separate fans that share a duct. Each bathroom pickup is a round adjustable exhaust valve that sets its airflow (12/3/2026).",
               "Set out to the Panasonic installation instructions the first unit came with (owner, 11/18/2026); check them against Broan's: the two outdoor hoods are more than 10 ft apart, every duct connection has 2 ft or more of straight run "
               "before its first elbow, the outdoor ducts are insulated, the unit hangs level on chains inside the conditioned attic, and the intake is well over 6 ft from the dryer and range hood outlets.",
               "The unit has motorized dampers at its ports, so the maker asks for no extra backdraft damper. The fresh air enters the top of the supply trunk about 2-1/2 ft past the plenum, clear of the electric heater (the maker wants no ERV duct within 2 ft of a furnace or its plenum). With the blower off, the ERV's own fan still sends the fresh air "
               "down the supply trunk to every register, so it works without the heat pump running. Whole house ventilation is about 75 CFM for this size and bedroom count, "
               "and a full boost is about 190 CFM, inside this unit's 210. The architect should confirm the size. The range hood cannot connect here, it has its own duct outdoors.",
               "Litter box exhaust (owner, 11/20/2026): a fourth pickup, 20 CFM from a low grille behind the litter box in the utility room. The bath grilles keep their 20 each, "
               "so the continuous setting goes from about 65 to 80 CFM (fresh air rises with it, the unit stays balanced). A 20 CFM constant airflow regulator on that branch "
               "holds it at 20 on boost too, so boost is unchanged for the bathrooms.",
               "Master toilet room (owner, 12/6/2026): a fifth pickup, a 20 CFM valve over the toilet in the bath 1 water closet, teed into the bath 1 exhaust where it comes up through the deck. "
               "The continuous setting goes from about 80 to 100 CFM (five pickups at 20). That is about 25 CFM more fresh air than the house needs, which the energy recovery core mostly pays for. "
               "Boost is limited by the unit's 210 CFM, not by the pickups: with the litter box held at 20, the other 190 splits across the bath valves in proportion to how they are set, so with all four at the same setting each gets roughly 45 to 50. The master shower drops from about 63 to about 48 on boost, but the master bath as a whole gets about 95. If the shower needs more, open its valve further than the toilet's when balancing. "
               "If the toilet room should not count toward the continuous rate, its valve can be closed down to about 10 CFM."],
        placement="In line with the heat pump, just south of it, hung low with its ports on top. The architect drew it west of HP-01.")),
]

# ------------------------------------------------------------------ ducts
DAMPER = "Manual volume damper at the takeoff, set when the system is air balanced (M-10 general notes)"
def supply(id, room, cfm, dia, points, grille=None, note=None, name=None, parent="supply_trunk", el=0):
    # cfm, parent (the duct this run is fed from) and el (extra equivalent length, ft) are read by tools/duct_balance.py
    d = dict(id=id, name=name or f"Supply to {room}", category="HVAC supply duct", system="hvac.supply", room=room, type="supply", shape="round", size=dia, points=points,
             cfm=cfm, parent=parent, damper=True,
             info=dict(model=f'{dia} in round, {cfm} CFM', specs=[["Airflow", f"{cfm} CFM (M-10)"], ["Duct", f"{dia} in round"], ["Damper", DAMPER]], notes=[note] if note else []))
    if el: d["el"] = el
    if grille: d["grilles"] = [grille]
    ducts.append(d)

XW, YN, YE, XJ = HP_CX, 12.0, round(built_face(15.491, "y", 30.0) + 0.77, 3), 29.2        # west leg x, north leg y, east leg y, jog x (east leg 1/4 in clear of bedroom 1's south wall, attic face y 15.49: at 16.1 it ran 1 3/4 in into it, tools/clash_audit.mjs 11/27/2026): against bedroom 1's door wall (west face x 30.25), the attic's east wall there (owner, 11/19/2026; it had stayed at 27.07 when that wall moved east from 28.12)
TRUNK_NOTE = ("Rerouted from M-10. The architect drew this trunk down the middle of the attic at y about 21.6 ft. The owner asked for it along the north wall of the attic, "
              "so it runs straight north from the heat pump with no turn (owner, 11/18/2026), then along the north attic wall all the way to bedroom 1's west wall, follows that wall south, then runs east along bedroom 1's south wall (owner, 11/17/2026: keep the middle of the attic free for storage). Size is the architect's 18 x 16 throughout, no reductions modelled.")
ducts.append(dict(id="supply_trunk", name="Supply trunk", category="HVAC supply duct", system="hvac.supply", type="supply", shape="rect", size=[18, 16], parent="supply_plenum", el=20,
    points=[[XW, HP_N - 2.0, ZTR], [XW, YN, ZTR], [XJ, YN, ZTR], [XJ, YE, ZTR], [41.2, YE, ZTR]],
    info=dict(model="18 x 16 in main trunk, 1,368 CFM", specs=[["Airflow", "1,368 CFM total"], ["Location", "On the attic deck against the north attic wall"]], notes=[TRUNK_NOTE])))
ducts.append(dict(id="supply_plenum", info_of="supply_trunk", type="supply", shape="rect", size=[26, 24], parent=None, points=[[HP_CX, HP_N - 0.75, DECK + 1.0], [HP_CX, HP_N - 2.05, DECK + 1.0]]))
def drop(x, y0, ys, zt=ZT):      # leave the trunk's side, drop into the truss space, run to ys
    return [[x, y0, DECK + 0.45], [x, y0 + (0.25 if ys > y0 else -0.25), zt], [x, ys, zt]]
# Service feed crossing (owner, 12/10/2026): the 200 A cable runs west along the bottom of the truss space just south of the solid
# truss ends over the closet. The ducts it passes under are strapped up tight to the attic deck, and the 8 in runs become a short
# 10 x 6 in flat oval (about the same area as the 8 in round) where it crosses, so it has about 2 in of room under them.
def ztop(d):                      # centre of a round d in duct strapped up to the underside of the attic deck
    return round(CEIL + TRUSS_IN / 12 - d / 24 - 0.01, 3)
SVC_YX = 17.75                   # where the service feed crosses, along the bottom chords, right past the solid ends. The study's cable conduit shares this web opening,
                                  # just south of it (12/22/2026; the feed was at 17.95 before)
OVAL = [10, 6]                    # flat oval drawn as a 10 x 6 in box
YOV = 18.6                         # the oval runs from the trunk takeoff to here, then a transition back to 8 in round
ZOV = round(CEIL + TRUSS_IN / 12 - OVAL[1] / 24 - 0.01, 3)
OVAL_NOTE = ("Service feed crossing (owner, 12/10/2026): from the trunk takeoff to about 2 ft south it is a 10 x 6 in flat oval strapped up to the attic deck, "
             "then a transition back to 8 in round, also strapped up to the deck. The 200 A service cable passes under the oval along the bottom chords. "
             "The oval has about the same area as the 8 in round; the balance check puts this register 1% lower than the plain 8 in.")
def oval_drop(id, x, ys):         # the oval piece (drawn), and the round run's points from the transition on
    ducts.append(dict(id=id + "_drop", info_of=id, type="supply", shape="round", size=8,
                      points=[[x, YE + 0.75, DECK + 0.45], [x, YE + 1.0, ZOV]]))
    ducts.append(dict(id=id + "_oval", info_of=id, type="supply", shape="rect", size=list(OVAL),
                      points=[[x, YE + 1.0, ZOV], [x, YOV, ZOV]]))
    return [[x, YOV, ztop(8)], [x, ys, ztop(8)]]

# The floor trusses sit on one 16 in grid across the house (they run continuous over the interior walls), so every
# truss bay lines up from room to room: trusses at x = TG + 4/3 k, bays centred halfway between (owner measured
# 16 in on centre from the west wall, 11/20/2026). Each bay has about 12 1/2 in clear between the chords.
# A duct may run north to south inside a bay at any size that fits, but anything crossing the trusses goes through
# the web openings, so it is round and 6 in or less (tools/truss_clash.py checks both).
TG = CFG["floor_trusses"].get("grid_x0", 0.7)
TSP = CFG["floor_trusses"]["spacing_in"] / 12
TEXTRA = CFG["floor_trusses"].get("extra_x", [])
def bay(x):                       # centre of the truss bay nearest x
    return round(TG + TSP / 2 + TSP * round((x - TG - TSP / 2) / TSP), 3)
def truss_xs(r, ext=(0.6, 42.4)):  # trusses over one region: the grid ones that fit inside it, plus the extra ones; a truss
    CW, E = CFG["floor_trusses"].get("chord_w_in", 3.5) / 12, 0.05   # tight to an exterior wall stays even where it overhangs the region's drywall line
    lo = r[0] + E + CW / 2 if r[0] > ext[0] else r[0] - CW
    hi = r[2] - E - CW / 2 if r[2] < ext[1] else r[2] + CW
    k0 = int((lo - TG) // TSP) - 1
    xs = [round(TG + k * TSP, 4) for k in range(k0, k0 + 200) if lo - 1e-6 <= TG + k * TSP <= hi + 1e-6]
    xs += [x for x in TEXTRA if lo - 1e-6 <= x <= hi + 1e-6]
    xs += [x for x, y0, y1 in CFG["floor_trusses"].get("extra_trusses", []) if lo - 1e-6 <= x <= hi + 1e-6 and y0 < r[3] - 0.1 and y1 > r[1] + 0.1]
    return sorted(xs)
# Solid trimmable ends (owner, 11/20/2026): where the trusses bear on the hall 2 north wall they are solid for a stretch south of
# it, so nothing can pass through them there. [x, y from, y to] per truss.
def _end(x, yw, inch):            # a negative length reaches north of the reference face
    return [x] + sorted([yw, round(yw + inch / 12, 3)])
TENDS = [_end(round(TG + k * TSP, 4), yw, inch) for k0, k1, yw, inch in CFG["floor_trusses"].get("solid_ends", []) for k in range(k0, k1 + 1)]
TENDS += [_end(x, yw, inch) for x, yw, inch in CFG["floor_trusses"].get("solid_ends_x", [])]
# Where each truss's web triangles start (owner, 11/20/2026: the triangles line up across every truss, whatever its solid end).
# The webs are laid out at the measured pitch from the end of the shortest solid end on the same bearing wall, at a web peak
# (the hall 1 west wall truss "ends at a web peak" after its 7 in block), so the openings line up from truss to truss and a
# duct crossing several of them can thread one row of triangles. A truss counts from its own bearing wall only south of it.
def _web_y0():
    faces = {}
    for x, y0_, y1_ in TENDS:
        faces.setdefault(round(y0_, 3), []).append(y1_)
    out = []
    for x, y0_, y1_ in TENDS:
        f = round(y0_, 3)
        if f in faces and y1_ > y0_ and f < 30:     # a north end (the south ends reach north of their face)
            out.append([x, min(faces[f]), f])              # [x, first peak, the bearing face it counts from]
    return out
TWEB0 = _web_y0()
def _reg_web0(xs_, r_):              # a truss with no solid end of its own takes the start its region's other trusses use
    ys = [w[1] for w in TWEB0 for x in xs_ if abs(w[0] - x) < 0.01 and w[2] < r_[3]]
    return max(set(ys), key=ys.count) if ys else None

S = "S"; N = "N"
# A wall register's back sits about 1/10 in behind the drywall face and its front stands about 0.6 in proud, so it shows
# from the room and its faces are never flush with the wall (tools/grille_reach.mjs checks every grille).
YC2 = CFG["roof"]["clerestory_wall_y"] + CFG["house"]["ext_wall_thickness"]   # south (kitchen side) face of the clerestory wall
YREG_S = round(YC2 + 0.25 / 12, 3)                # centre of a register on that face, 0.7 in thick
# north wall trunk: high sidewall registers straight through the attic wall into the vaulted north rooms
supply("s_closet3", "Closet 3", 26, 6, [[3.3, YN - 0.6, 11.0], [3.3, 10.6, 11.0]], dict(at=[3.3, 10.62, 11.0], size=[10, 6], wall=N), "High sidewall register through the attic wall.")
supply("s_closet2", "Closet 2", 32, 6, [[4.7, YN - 0.6, 11.0], [4.7, 10.3, 11.0], [4.7, 5.5, 10.25]], dict(at=[4.7, 5.44, 10.25], size=[10, 6], wall=N), "Runs exposed along the ceiling of closet 3 to reach closet 2. ASSUMED.")
# Bedroom 2's supply is now LOW, in the old return stack, and its return high (owner, 12/6/2026): built with the returns below.
# Study (owner, 11/18/2026): it is one of the most used rooms, has computers in it (about 1 kW, the owner 11/19/2026) and needs good
# circulation with the door shut. 1 kW of computers, screens and a person is about 3,400 Btu/h; in cooling the supply is about 20 F
# below the room, so it takes about 160 CFM (CFM = Btu/h / (1.08 x dT)) against M-10's 104.
# The owner, 11/19/2026 (picked on a card after bedroom 1's door wall moved): no exposed duct along the ceiling, no booster fan and no
# motorized damper. Two 8 in high sidewall registers in the door wall, east of the high return. Later the same day he had the trunk's
# elbow moved east against bedroom 1's door wall, so the trunk passes right behind both registers and each is a stub about 8 in long
# straight off its north face, like bedroom 2's. tools/duct_balance.py: each gets about 110% of its 80 CFM with every damper open,
# and with the door shut the high return and the two low stacks bring back about 84% at about 0.5 Pa. cfm 98 each is in M-10's
# units: the tool scales every register to the 1,368 CFM system, which makes these 80 each.
XS1, XS2 = 27.9, 29.5                             # register centres; the trunk's north leg now ends at x 29.95 and the deck at bedroom 1's door wall, x 30.25
STUDY_NOTE = ("Two of these, side by side, replace the exposed duct, booster fan and motorized damper (owner, 11/19/2026). Sized for about 1 kW of computers, "
              "screens and a person: about 160 CFM in cooling, against M-10's 104. The supply trunk runs right behind this wall (its elbow moved east to bedroom 1's "
              "door wall for this, the owner 11/19/2026), so each register is a stub about 8 in long straight off the trunk. Nothing passes through a floor truss.")
STUDY_REG = ("Registers: long throw, bar type with adjustable blades, aimed along the sloped ceiling at the window about 10 ft away, so the air crosses the "
             "desk before it comes back. The supply and the returns are all in this wall, and a short throw register would let part of the air slip "
             "straight into the high return beside it.")
STUDY_FIXED = ("The airflow is fixed. The hand damper on each run is reached from the attic: open in summer, part closed in winter, when the computers "
               "already heat the room. An outlet on the attic side of this wall would let a motorized damper replace the hand ones later. The rest of the "
               "house gives up about 5% of its air for this unless the blower is set near 1,440 CFM instead of 1,368.")
# 11/29/2026 (owner): his desktop PC moves out of the study into a rack mount case in the attic server rack, with fiber display and USB
# cables down to the desk. Without about 800 W to 1 kW of computer heat the room needs about half the air, so it keeps one register (the
# east one, furthest from the high return so the air crosses the room first), the high return and the west low stack. The owner picked this
# on a card. tools/duct_balance.py, door shut: 93% of the study's air comes back through its own returns (83% before), bedroom 1 stays 73%.
PC_ATTIC = CFG.get("study", {}).get("pc_in_attic", False)
STUDY_PC_NOTE = ("One register since 11/29/2026 (owner): his desktop PC lives in the attic server rack, so the study only carries the screens, a laptop and "
                 "a person, about 80 CFM. The west register and the east low return stack were dropped; the freed stack bay carries the cable conduit.")
for _k, _x in enumerate([] if PC_ATTIC else [XS1, XS2]):   # PC_ATTIC: one LOW supply in the old return stack, built with the returns below
    supply("s_study" if _k == 0 else "s_study2", "Bedroom 4 / study", 98, 8, [[_x, YN - 0.6, 11.0], [_x, 10.6, 11.0]],
           dict(at=[_x, 10.62, 11.0], size=[14, 6], wall=N), STUDY_PC_NOTE if PC_ATTIC else STUDY_NOTE,
           name="Supply to Bedroom 4 / study" if PC_ATTIC else f"Supply to Bedroom 4 / study, {'west' if _k == 0 else 'east'} register")
    if PC_ATTIC:
        ducts[-1]["info"]["model"] = "8 in round, about 80 CFM"
        ducts[-1]["info"]["specs"] = [["Airflow", "About 80 CFM for the room (M-10 has 104)"], ["Duct", "8 in round stub straight off the trunk"],
                                      ["Register", "14 x 6 in high sidewall, long throw"], ["Damper", "Manual volume damper at the takeoff, reached from the attic"]]
        ducts[-1]["info"]["notes"] += [STUDY_REG]
        continue
    ducts[-1]["info"]["model"] = "8 in round, about 80 CFM, one of two"
    ducts[-1]["info"]["specs"] = [["Airflow", "About 80 CFM each, 160 for the room (M-10 has 104 for the room)"], ["Duct", "8 in round stub straight off the trunk"],
                                  ["Register", "14 x 6 in high sidewall, long throw"], ["Damper", "Manual volume damper at the takeoff, reached from the attic"]]
    ducts[-1]["info"]["notes"] += [STUDY_REG, STUDY_FIXED]
supply("s_hall2a", "Hall 2", 15, 6, drop(bay(14.4), YN + 0.75, 17.8), dict(at=[bay(14.4), 17.8, CEIL - 0.02], size=[8, 6]))
supply("s_hall2b", "Hall 2", 16, 6, drop(bay(20.5), YN + 0.75, 13.8), dict(at=[bay(20.5), 13.8, CEIL - 0.02], size=[8, 6]))
# west leg
XB3 = bay(3.7)                                    # bottom takeoff under the trunk, in the truss bay below it
YB3 = 20.9                                        # its register, south of the fan (owner, 12/25/2026: fan in the middle of the room, no duct over it). At y 16.6 the centred blades swept under it
supply("s_bed3", "Bedroom 3", 127, 8, [[XB3, 13.4, DECK + 0.3], [XB3, 13.4, ZT], [XB3, YB3, ZT]], dict(at=[XB3, YB3, CEIL - 0.02], size=[14, 8]),
       "Bottom takeoff from the trunk into the truss bay below it, then about 7 1/2 ft south in that same bay to a ceiling register, clear of the fan in the middle of the room (moved 4.3 ft south 12/25/2026). It crosses no truss, so it can be 8 in: "
       "the 6 in run that crossed one truss carried only about three quarters of this room's air (duct balance check, 11/18/2026).")
# south main: drops from the west side of the supply plenum into the first truss bay at the west wall and runs south in it. Each kitchen and powder
# register then gets its own round branch through the truss webs (a rectangular main cannot cross the trusses).
XM = bay(2.7)                                     # second bay from the west wall: the geo risers fill the first one (16 in trusses, 11/20/2026)
KY = CFG["roof"]["clerestory_wall_y"] - 0.02 - 7 / 12   # centreline of the kitchen duct on the deck, tight against the attic side of the clerestory wall
KZ = DECK + 4 / 12 + 0.02                         # centre of an 8 in tall duct lying on the deck
SMAIN_END = KY
ducts.append(dict(id="supply_south_main", name="South supply main", category="HVAC supply duct", system="hvac.supply", type="supply", shape="rect", size=[12, 10],
    points=[[XM, HP_N - 1.4, DECK + 0.2], [XM, HP_N - 1.4, ZT], [XM, SMAIN_END, ZT]], parent="supply_plenum", el=50,
    info=dict(model="12 x 10 in in the second truss bay from the west wall, then up onto the deck for the kitchen", specs=[["Serves", "Kitchen and dining 3 x 127 CFM, pantry 22, powder 15, utility 18"]],
      notes=["New. On M-10 these rooms were fed by branches crossing the attic floor. Here the main runs south in a truss bay near the west wall, "
             "which is parallel to the trusses so a rectangular duct fits. 12 x 10 in, not 14 x 8: the 16 in trusses leave about 12 1/2 in between them (owner, 11/20/2026). The small utility and powder branches cross the trusses at 6 in. "
             "At the clerestory wall the main comes up through the deck and feeds the kitchen duct, so the big kitchen runs never pass through a truss (owner, 11/18/2026). Sizes are schematic."])))
ducts.append(dict(id="s_pantry", name="Supply to Pantry", category="HVAC supply duct", system="hvac.supply", room="Pantry", type="supply", shape="rect", size=[10, 6],
    points=[[XM, 31.0, ZT], [XM, 31.0, CEIL + 0.05]], cfm=22, parent="supply_south_main", damper=True, grilles=[dict(at=[XM, 31.0, CEIL - 0.02], size=[10, 6])],
    info=dict(model="10 x 6 in ceiling register on the bottom of the south main, 22 CFM", specs=[["Airflow", "22 CFM (M-10)"], ["Damper", "Opposed blade damper in the register"]], notes=[])))
supply("s_utility", "Utility", 18, 6, [[XM, 26.5, ZT], [3.1, 26.5, ZT]], dict(at=[3.1, 26.5, CEIL - 0.02], size=[8, 6]), parent="supply_south_main", note="Extra capacity for the utility room computers is on the owner's wish list and not sized yet.")
supply("s_powder", "Powder", 15, 6, [[XM, 29.2, ZT], [9.5, 29.2, ZT]], dict(at=[9.5, 29.2, CEIL - 0.02], size=[8, 6]), parent="supply_south_main", note=
       "Round branch off the south main through the pantry trusses. Ceiling register in the northeast corner by the door, about 4 ft from the "
       "exhaust over the toilet (owner, 11/18/2026: move them apart; the 9 ft flat ceiling leaves no way to bring this one in low).")
# Kitchen (owner, 11/18/2026): run it higher, out of the floor, so it can be bigger. The main rises through the deck at the clerestory
# wall and a 14 x 8 duct lies on the deck tight against that wall, over the pantry and powder room. Each register is a short 8 in stub
# straight through the wall, like the bedroom registers on the north trunk. Nothing here crosses a truss.
KX = [bay(3.0), bay(7.0), bay(11.0)]
ducts.append(dict(id="supply_kitchen_riser", info_of="supply_kitchen_main", type="supply", shape="rect", size=[12, 10], parent="supply_south_main", el=30,
    points=[[XM, KY, ZT], [XM, KY, KZ]]))
ducts.append(dict(id="supply_kitchen_main", name="Kitchen supply duct", category="HVAC supply duct", system="hvac.supply", type="supply", shape="rect", size=[14, 8], parent="supply_kitchen_riser",
    points=[[XM, KY, KZ], [KX[-1] + 0.6, KY, KZ]],
    info=dict(model="14 x 8 in on the attic deck along the clerestory wall, 381 CFM", specs=[["Serves", "Kitchen and dining, 3 x 127 CFM"], ["Location", "On the deck over the pantry and powder room, against the kitchen wall"]],
      notes=["Replaces three 6 in branches through the pantry and powder trusses, which carried only about 70% of the kitchen's air (duct balance check, 11/18/2026). "
             "The owner, 11/18/2026: run the kitchen ducts higher so they are not in the floor and can be larger. It takes a strip of deck 14 in wide along the wall. ASSUMED size."])))
for k, x in enumerate(KX):
    supply(f"s_kitchen{k+1}", "Kitchen / dining", 127, 8, [[x, KY + 0.55, KZ], [x, YC2 - 0.03, KZ]], dict(at=[x, YREG_S, KZ], size=[14, 6], wall=S), parent="supply_kitchen_main", note=
           "High sidewall register in the clerestory wall, about 11 in higher than before, on a short 8 in stub from the kitchen duct on the attic deck. M-10 had the third one at x about 17 ft, reached by a duct across the open living room, so it moved west.")
# east leg
YS = YE + 0.75
XL, XLV = bay(28.0), bay(26.7)                     # laundry and living 1 in neighbouring bays: at 16 in on centre one bay is too narrow for both
# The elbow moved east of this bay (owner, 11/19/2026), so these two leave the west face of the trunk's north to south leg, run about
# a foot west on the deck and then drop into the bay as before.
LEDGE = CFG["loft"].get("ladder_design") == "north_ledge"      # the loft stair's corner ledge (owner, 12/21/2026) hangs right over living 2's register, which drops 1 1/4 in to clear its frame
def drop_w(x, y0, ys):
    return [[XJ - 0.6, y0, DECK + 0.45], [x, y0, DECK + 0.45], [x, y0 + 0.25, ZT], [x, ys, ZT]]
supply("s_laundry", "Laundry", 40, 6, drop_w(XL, 15.9, 19.0), dict(at=[XL, 19.0, CEIL - 0.02], size=[10, 6]))
supply("s_living1", "Living", 70, 7, [[bay(23.7), YN + 0.5, DECK + 0.3], [bay(23.7), YN + 0.5, ZT], [bay(23.7), 22.62, ZT]], dict(at=[bay(23.7), 22.9, ZT], size=[10, 6], wall=S),
       "Drops straight out of the bottom of the trunk into the truss bay its register sits in and runs south in that bay (owner, 12/23/2026: no runs on the attic deck). "
       "7 in (owner, 11/18/2026): at 6 in this was the weakest supply in the house. The owner measured the web openings (11/20/2026): a 7.4 in circle fits, so 7 in passes.")
# Living 2 (owner, 12/22/2026): with the loft stair on the north wall its register sat under the corner ledge and blew into the ledge's frame,
# so it moved west to the bay at x 26.66, about 1 1/2 ft above the stair's upper treads, blowing across them into the room.
L2_X = XLV if LEDGE else bay(29.7)
L2_OV = [9, 5]                                    # flat oval with about the area of the 7 in round, short enough to pass over the study conduit
Z_L2OV = round(CEIL + TRUSS_IN / 12 - L2_OV[1] / 24 - 0.01, 3)
ducts.append(dict(id="s_living2_drop", info_of="s_living2", type="supply", shape="round", size=7,
                  points=[[XLV, YN + 0.5, DECK + 0.3], [XLV, YN + 0.75, Z_L2OV]]))
ducts.append(dict(id="s_living2_oval", info_of="s_living2", type="supply", shape="rect", size=list(L2_OV),
                  points=[[XLV, YN + 0.75, Z_L2OV], [XLV, 13.9, Z_L2OV]]))
supply("s_living2", "Living", 70, 7, [[XLV, 13.9, ztop(7)], [XLV, 14.15, ZT], [XLV, 22.62, ZT]], dict(at=[L2_X, 22.9, ZT], size=[12, 6], wall=S),
       "Hall 1 has no supply of its own (owner, 11/17/2026): one 3 ft from the main return would short circuit into it. Its 48 CFM from M-10 is split between the two living registers, which open onto the hall through the 8 ft wide cased opening. "
       + ("Since 12/22/2026 (owner) it sits west of the loft stair's corner ledge instead of under it, about 1 1/2 ft above the upper treads, so it blows across the stair into the room. "
          "" if LEDGE else ""))
ducts[-1]["el"] = 22                               # the drop, its turn and the oval, which the balance check does not count from the points
# Living 1 and 2 (owner, 12/23/2026): nothing on the attic deck. Each drops straight out of the bottom of the trunk's north leg, which
# lies right over the truss bays the two registers sit in, and runs south in its own bay to the wall with no truss crossings. Living 2
# drops right under the trunk too (owner, 12/29/2026: down into the floor further north, no deck stub): a short 9 x 5 in flat oval
# strapped up to the deck carries it over the study's cable conduit, which crosses its bay on the bottom chords at y 13.3, then it
# turns back into 7 in round. The deck between the trunk and the living room wall stays clear for storage and the server rack, and the bay between them
# (x 25.32) is left empty for the rack's cables.
XC1 = bay(38.7)                                   # the closet's east bay (owner, 12/7/2026): it was over the west wall shelving; here it sits over the open floor of the
supply("s_closet1", "Closet 1", 33, 6, drop(XC1, YS, 19.2, ztop(6)), dict(at=[XC1, 19.2, CEIL - 0.02], size=[6, 10]),   # east bay, next to the exterior wall, and its air crosses the closet on the way out
       "Over the open middle of the closet's east bay, by the exterior wall, so the air sweeps the whole closet on its way out through the doors (owner, 12/7/2026). "
       "Its own truss bay: the master shower exhaust is one bay east and the master bedroom supply takeoffs are on the trunk's other face.")
XB1A, XB1 = bay(34.7), bay(36.0)                  # bath 1 and the loft in neighbouring bays (16 in trusses leave too little room for both in one)
supply("s_bath1", "Bath 1", 49, 6, drop(XB1A, YS, 27.6, ztop(6)), dict(at=[XB1A, 27.6, CEIL - 0.02], size=[10, 6]), "Runs in the loft floor.")
# Loft (owner, 12/23/2026): a LOW wall register on the loft's north wall instead of the floor register. The 8 in run stops in its truss
# bay under that wall and turns up a 14 x 3-1/4 in stack in a stud bay of the wall (2x6 framing, 6 3/4 in with drywall) to a 12 x 6
# register about 1 ft above the loft floor, blowing south across it. Below the wall here is the bath 1 / closet 1 opening, so the only
# plate it passes is the loft wall's own bottom plate.
LOFT_WY = 22.611                                   # middle of the loft north wall's studs (loft face 22.918, attic side bare at 22.356)
LOFT_STK = [14, 3.25]
supply("s_loft", "Loft", 88, 8, oval_drop("s_loft", XB1, LOFT_WY), dict(at=[XB1, 22.9, DECK + 1.0], size=[12, 6], wall=S),
       "Low wall register on the loft's north wall, blowing south across the floor (owner, 12/23/2026; it was a floor register). "
       "The 8 in run stays in one truss bay to the foot of the wall, then a 14 x 3-1/4 in stack rises in a stud bay of the wall. "
       "8 in, up from 6 in: the run stays in one truss bay, so the 6 in limit on crossing trusses does not apply (duct balance check, 11/18/2026).", el=36)
ducts[-1]["info"]["notes"].append(OVAL_NOTE)
ducts[-1]["info"]["specs"] = ducts[-1]["info"].get("specs", []) + [["Register", "12 x 6 in low sidewall, about 1 ft above the loft floor, blades level"],
                                                                 ["Stack", "14 x 3-1/4 in in one stud bay of the loft north wall; frame the bay 14-1/2 in clear at x 36 ft"]]
ducts.append(dict(id="s_loft_head", info_of="s_loft", type="supply", shape="rect", size=[11, 4],      # boot in the truss bay: the 8 in in its side, the stack on top
                  points=[[XB1, LOFT_WY, ztop(8) - 0.36], [XB1, LOFT_WY, DECK - 0.01]]))
ducts.append(dict(id="s_loft_stack", info_of="s_loft", type="supply", shape="rect", size=list(LOFT_STK),
                  points=[[XB1, LOFT_WY, DECK + 0.01], [XB1, LOFT_WY, DECK + 1.0 + 0.25]]))
for k, x in enumerate([31.7, 37.7]):
    supply(f"s_family{k+1}", "Entry / family", 112, 8, oval_drop(f"s_family{k+1}", bay(x), YC2 - 0.03), dict(at=[bay(x), YREG_S, ZT], size=[14, 6], wall=S), "Runs in the loft floor to a high sidewall register. 8 in, up from 7 in: 19 ft long but all in one truss bay, so it can be the full size the trusses allow (duct balance check, 11/18/2026).", el=6)
    ducts[-1]["info"]["notes"].append(OVAL_NOTE)
# Bedroom 1's supply is now LOW, in the two old return stacks, and its return HIGH into the header box behind the wall (owner,
# 12/6/2026): built with the returns below.
XB1S = 35.3

# ------------------------------------------------------------------ returns
# Main: the architect's M-10 return, a 34 x 10 grille high on the hall 1 west wall. Behind it a boot box sits in one truss bay
# (parallel to the trusses, so it fits), rises straight up through the deck, and a 34 x 10 trunk on the deck runs to the
# return plenum at the heat pump.
# Bedrooms: low grilles with a stack up the stud bay into the trusses, then round flex. Flex runs north to south in a bay
# where it can, and crosses the trusses only at 6 in or less, through the web openings. Every run ends at the return
# plenum box on the deck at the heat pump.
DK = DECK + 5 / 12                                # centre of a 10 in tall duct lying on the deck
LOW = 1.0                                         # centre of a low return grille, 8 in tall, its bottom 8 in above the floor
STK = [14, 2.5]                                   # wall stack: 14 x 2-1/2 in, kept inside a 3-1/2 in stud bay (w runs along plan x)
PZ = DECK + 1.0                                   # centre of the 24 in tall plenum box on the deck
def ret(id, name, size, points, grilles=None, note=None, info_of=None, model=None, flex=False, parent="return_plenum", el=0, **calc):
    # parent (the duct this one empties into), el (extra equivalent length, ft) and calc (k, n, room, intake, calc) are read by tools/duct_balance.py
    d = dict(id=id, name=name, category="HVAC return duct", system="hvac.return", type="return", points=points, parent=parent, **calc)
    if el: d["el"] = el
    if isinstance(size, (int, float)):
        d.update(shape="round", size=size)
        if flex: d["flex"] = True
    else: d.update(shape="rect", size=size)
    if info_of: d["info_of"] = info_of
    else: d["info"] = dict(model=model or (f"{size} in round flex" if flex else f"{size[0]} x {size[1]} in"), notes=[note] if note else [])
    if grilles: d["grilles"] = grilles
    ducts.append(d)
    return d

def stack(id, x, y, info_of, parent, room, size=STK, top=ZT):   # a return stack from a low grille up the stud bay into the truss space
    ret(id, None, size, [[x, y, LOW - 0.33], [x, y, top]], info_of=info_of, parent=parent, room=room, intake=True, el=75)

def bend(pts, r=0.55):
    """Flex duct does not turn sharp corners: round every corner off with a short arc of radius about r ft."""
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u = [b[i] - a[i] for i in range(3)]; v = [c[i] - b[i] for i in range(3)]
        lu = sum(t * t for t in u) ** 0.5; lv = sum(t * t for t in v) ** 0.5
        if lu < 1e-6 or lv < 1e-6:
            continue
        k = min(r, lu / 2, lv / 2)
        p0 = [b[i] - u[i] / lu * k for i in range(3)]; p2 = [b[i] + v[i] / lv * k for i in range(3)]
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):            # quadratic Bezier through the corner
            out.append([round((1 - t) ** 2 * p0[i] + 2 * (1 - t) * t * b[i] + t * t * p2[i], 3) for i in range(3)])
    out.append(pts[-1])
    out = _Bent(out); out.raw = [list(q) for q in pts]; out.r = r   # the corners, kept so _thread_ducts can move a leg and bend it again
    return out
class _Bent(list):
    pass

RFLEX = ("Round flex duct: a rectangular duct cannot pass through open web floor trusses, and 11-7/8 in trusses leave about 8-7/8 in between the chords. "
         "Runs that go north to south lie in one truss bay, parallel to the trusses, where a bigger round fits. Runs that cross the trusses go through "
         "the web openings at 6 in or less. For reference, SBCA's floor truss guidance lists about 5-5/8 in round through the end panel of a 12 in deep "
         "truss and 7 to 8 in through the larger interior panels, so the truss maker should confirm the opening sizes on the truss drawings, or build a "
         "duct chase where these runs cross. Flex is fine for returns inside the conditioned envelope if it is pulled tight with gentle bends. Sizes are ASSUMED "
         "until the architect or the HVAC installer sizes them.")

RY = 24.8                                          # the main return's centreline: above the utility room door, in line with the heat pump's filter side
# Quiet main return (owner, 11/18/2026: do everything we can to cut the noise at this grille). About 1,030 CFM comes back here.
# The grille is twice as tall and sits higher on the hall 1 wall, above the attic deck, so it opens into a lined box on the deck
# instead of a boot in the trusses. The air turns down inside the box, turns again into a taller lined trunk, and turns a third
# time into the filter, so there is no straight line for blower noise from the heat pump to the hall.
RG_H = 20                                          # grille height, in
RG_Z = DECK + 14 / 12 + RG_H / 24 + 0.1 + 2.0      # grille centre: about 14 ft 2 in up (owner, 12/30/2026: raised 2 ft, so it takes the warm air that collects in the vault and is farther from ears)
RT_H = 14                                          # lined trunk height, in
DKM = DECK + RT_H / 24                             # centre of the trunk lying on the deck
ret("return_main", "Main return (M-10)", [34, RG_H], [[11.64, RY, RG_Z], [11.06, RY, RG_Z]], parent="return_main_riser", intake=True, k=1.0,
    grilles=[dict(at=[12.15, RY, RG_Z], size=[34, RG_H], wall="E")])
ducts[-1]["info"] = dict(model=f"34 x {RG_H} in grille, lined drop box and 34 x {RT_H} in lined trunk, 1,368 CFM system (M-10)",
    specs=[["Serves", "Living, kitchen, dining, family and the halls, plus what leaves the bedrooms under their doors"], ["Grille", f"34 x {RG_H} in, high on the hall 1 wall. About 220 fpm at the face, down from about 440 fpm at 34 x 10"],
           ["Drop box", f"14 x 36 in, on the deck behind the grille, 1 in acoustic duct liner"], ["Trunk", f"34 x {RT_H} in on the attic deck, 1 in acoustic duct liner, about 6 ft"],
           ["Turns", "Three between the grille and the filter: down in the box, into the trunk, and into the return plenum"]],
    notes=["The architect's M-10 return is one 34 x 10 grille in hall 1 and a 34 x 10 return trunk to HP-01. The owner, 11/18/2026: make it as quiet as possible, with a larger grille and "
           "an elbow or two so the sound bounces before it reaches the hall. The grille is 34 x 20 and sits above the attic deck on the same wall, over the utility room door. "
           "The owner raised it 2 ft on 12/30/2026, to about 14 ft 2 in at its centre: it pulls the warm air that collects high in the vault, and it is farther from the ear. It opens into a lined box that turns the air down to the deck, then a lined trunk runs west into the return plenum. Nothing is in the floor trusses any more.",
           "To go further: a deeper filter grille style frame with a sound attenuating liner, flexible connectors at the heat pump, and a turning vane free square elbow (lined) all help. "
           "Liner takes 1 in off each inside face, so the trunk is drawn 4 in taller than M-10's. Sizes and route ASSUMED."])
RP_N = HP_Y - 2.035                                # the plenum box covers the 36 in filter rack on the coil (north) half of the unit
RP_S = RP_N + 3.2                                  # and stops there, so the TXV and filter drier access south of it stays open (GZT manual p.17, area A-2)
RP_E = HP_X + 0.22 + 14 / 12                       # its east face, where the trunk comes in
RPX = bay(7.7)                                     # the bedroom flex runs come up into the bottom of the trunk in this truss bay
XMR = 11.06                                        # the drop box, tight against the attic side of the hall 1 wall
ret("return_main_riser", None, [14, 36], [[XMR, RY, RG_Z + RG_H / 24], [XMR, RY, DECK + 0.02]], info_of="return_main", parent="return_main_deck", k=1.0)
ret("return_main_deck", None, [34, RT_H], [[XMR - 7 / 12, RY, DKM], [RP_E, RY, DKM]], info_of="return_main", k=1.0)
# Utility room: no transfer grille (owner, 12/3/2026). The room gets about 18 CFM of supply and the litter box exhaust takes 20 out,
# so it runs slightly under suction and the difference comes in under the door and through the cat flap, which carries the smell
# away from the door. The 12 x 12 grille and lined sleeve to the attic (11/18/2026) are gone.
ret("return_plenum", "Return plenum box", [14, 24], [[RP_E - 7 / 12, RP_S, PZ], [RP_E - 7 / 12, RP_N, PZ]], parent=None,
    model="14 x 24 in return plenum box on the deck, along the heat pump's filter rack",
    note="The return trunk comes straight into its east face. The bedroom flex runs come up through collars in the bottom of the trunk just east of it. "
         "The box sits on the deck along the AFR1836A filter rack on the heat pump's east side. Size ASSUMED.")

# Bedrooms 2 and 3 (owner, 11/17/2026): bedroom 3's grille moved from beside the bed to its north wall. Both grilles are in
# the wall the two rooms share, in neighbouring stud bays, and both stacks rise into the trusses over bedroom 3, where they join.
# Bedroom 3 has a second grille and stack one bay west (duct balance check, 11/18/2026): one 14 x 2-1/2 in stack chokes 127 CFM.
# The owner measured the studs in this wall (11/20/2026, [framing] stud_lines): each stack sits in a measured stud bay and its
# stack ends in a stack head in the truss bay above, which sits about 2 in east of the stud bay.
def stud_bay(x, line=0, min_in=14.2):
    sl = CFG["framing"]["stud_lines"][line]
    ed = ([sl["x0"] + e / 12 for e in sl["right_edges_in"]] if "right_edges_in" in sl
          else sorted(sl["x0"] - e / 12 + 1.5 / 12 for e in sl["west_edges_in"]))   # east edges either way
    bays = [((a + b - 1.5 / 12) / 2, b - 1.5 / 12 - a) for a, b in zip(ed, ed[1:]) if b - 1.5 / 12 - a > min_in / 12]
    return round(min(bays, key=lambda c: abs(c[0] - x))[0], 3)

# Stack heads (owner, 11/21/2026): the round flex used to leave the top of each stack in a bend that swung north past the
# wall and showed through the drywall of the vaulted room on the other side (bedroom 2 and the study, above 9 ft). An 11 7/8 in
# truss space has no room for a real elbow, so each stack ends in a stack head instead: a sheet metal box that sits on the top
# plate in the truss bay above the stud bay, takes the 14 x 2-1/2 in stack in its bottom and has a round collar on its south
# face. The round runs straight south off that collar, level in the truss bay, so nothing turns inside or beside the wall.
# The stud bay and the truss bay above it are about 2 in apart, so the head is as wide as the part they share (about 12 in).
WALL_N = 10.658                                    # north drywall face of the hall 2 north wall, which carries on up as bedroom 2's and the study's vaulted wall
HEAD_D = 4.0                                       # stack head depth (in), north to south: from 1/2 in behind that face to just past the wall's south face
STACK_HEAD_NOTE = ("Each stack ends in a stack head on the top plate (owner, 11/21/2026): a sheet metal box in the truss bay over the stud bay, "
                   "with the stack in its bottom and a round collar on its south face. The round runs straight south off it, so there is no elbow "
                   "beside the wall to stick through the drywall of the vaulted room on the other side. The head is about 12 x 4 in, as wide as the "
                   "part of the stud bay that sits under the truss bay (they are about 2 in apart).")
def stack_head(id, sx, xr, info_of, parent, dia, line=0):
    """Stack head over the stud bay stack at sx, under truss bay xr: returns the [x, y, z] where its round collar starts."""
    sl = CFG["framing"]["stud_lines"][line]
    ed = sorted(sl["x0"] + e / 12 for e in sl["right_edges_in"])
    a = max(e for e in ed if e < sx); b = min(e for e in ed if e > sx) - 1.5 / 12   # the stud bay's clear span
    cw = CFG["floor_trusses"].get("chord_w_in", 3.5) / 12
    lo, hi = max(a, xr - TSP / 2 + cw / 2) + 0.25 / 12, min(b, xr + TSP / 2 - cw / 2) - 0.25 / 12   # shared span, 1/4 in clear each side
    y0 = WALL_N + 0.5 / 12; y1 = y0 + HEAD_D / 12
    top = min(ZT + dia / 24 + 0.5 / 12, CEIL + TRUSS_IN / 12 - 0.25 / 12)
    w = round((hi - lo) * 12, 2)
    ret(id, None, [w, HEAD_D], [[round((lo + hi) / 2, 3), round((y0 + y1) / 2, 3), CEIL + 0.01], [round((lo + hi) / 2, 3), round((y0 + y1) / 2, 3), round(top, 3)]],
        info_of=info_of, parent=parent, el=0)
    ducts[-1]["stack_head"] = True
    return [xr, round(y1 - 0.02, 3), ZT]

# Low supplies (owner, 12/6/2026, after the room air mixing study): heating comes first, so the north bedroom, the study and
# bedroom 1 swap their supply and return. Supply air about 25 F warmer than the room, blown level a few inches above the floor,
# spreads across the floor before it rises, and the room keeps mixing between blower cycles; from a high register the warm air
# stays under the ceiling and the return beside it takes part of it straight back. CFD (tools/airflow, round 5): air diffusion
# index in heating 0.52 to 0.83 (bedroom 2), 0.65 to 0.91 (bedroom 1), 0.56 to 0.92 (study); ankle to head 2 to 4 F instead of 4 to 9.
# Cooling gets slightly worse (cool air pools on the floor), which the owner accepted: in summer there is solar power to spare.
SWAP_NOTE = ("Supply LOW and return HIGH since 12/6/2026 (owner, after the room air mixing study): warm supply air blown level just above the floor spreads "
             "across it before it rises, so heating mixes well and stays even between blower cycles. The old return stack in this wall now carries the supply, "
             "and a high grille where the supply register was is the return. Register: low sidewall, blades set level (not up), sized to throw "
             "most of the way across the room. Cooling mixes a little less well (cool air settles on the floor); a ceiling fan on low evens it out.")
def low_supply(id, room, cfm, sx, xr, line, dia, note, name=None, reg=(12, 6), el=60):
    """Bottom takeoff from the trunk's north leg into truss bay xr, north in that bay to a stack head over stud bay sx, down the stack to a low register."""
    c = stack_head(id + "_head", sx, xr, id, id, dia, line=line)
    h = ducts[-1]; h.update(category="HVAC supply duct", system="hvac.supply", type="supply"); h.pop("name", None)
    supply(id, room, cfm, dia, [[xr, YN, DECK + 0.3], [xr, YN, ZT], c], dict(at=[sx, 10.64, LOW], size=list(reg), wall=N), note, name=name, el=el)
    ducts.append(dict(id=id + "_stack", info_of=id, type="supply", shape="rect", size=list(STK), points=[[sx, 10.8, LOW - 0.25], [sx, 10.8, CEIL + 0.03]]))
    return ducts[-2]

SR3, SR2, SR3B = stud_bay(8.0), stud_bay(9.3), stud_bay(6.6)
XR3, XR2, XR3B = bay(SR3), bay(SR2), bay(SR3B)       # the truss bays over those stud bays
r = ret("return_bed23", "Bedrooms 2 and 3 return", 10, bend([stack_head("return_bed3_head", SR3, XR3, "return_bed23", "return_bed23", 10), [XR3, RY - 0.7, ZT], [XR3, RY - 0.7, DECK + 0.2]]), flex=True, el=25,
        grilles=[dict(at=[SR3, 10.97, LOW], size=[14, 8], wall=S), dict(at=[SR3B, 10.97, LOW], size=[14, 8], wall=S)])
r["info"]["specs"] = [["Serves", "Bedroom 3 (two low grilles on its north wall). Bedroom 2's low grille became its supply on 12/6/2026"],
                      ["Duct", "About 12 x 2-1/2 in wall stacks, 6 in flex from bedroom 3's second stack through one truss, 10 in flex south in one truss bay to the plenum"],
                      ["Crosses", "One truss from each side, at 6 in. No supply runs"]]
r["info"]["notes"] = ["Bedroom 3's grille moved from its south wall, next to the bed, to its north wall (owner, 11/17/2026). It shares that wall with bedroom 2, "
                      "so the stacks rise side by side into the trusses over bedroom 3 and join there: bedroom 2's 6 in flex crosses one truss into bedroom 3's bay and "
                      "tees into a 10 in flex that runs south in that bay, parallel to the trusses, to the return plenum box at the heat pump.",
                      "Bedroom 3 has two grilles and two stacks (duct balance check, 11/18/2026): a 14 x 2-1/2 in stack is all a 2x4 wall holds, and one of them alone "
                      "passed only about three quarters of the room's 127 CFM.", STACK_HEAD_NOTE, RFLEX]
stack("return_bed3_stack", SR3, 10.8, "return_bed23", "return_bed23", "Bedroom 3", top=CEIL + 0.03)
stack("return_bed3_stack2", SR3B, 10.8, "return_bed23", "return_bed3b", "Bedroom 3", top=CEIL + 0.03)
# the two branches cross their one truss square on (a slanted crossing needs a wider web opening), then slant into the main run
ret("return_bed3b", None, 6, bend([stack_head("return_bed3b_head", SR3B, XR3B, "return_bed23", "return_bed3b", 6), [XR3B, 13.28, ZT], [XR3 - 0.45, 13.28, ZT], [XR3, 13.7, ZT]], 0.4), flex=True, info_of="return_bed23", parent="return_bed23", el=30)
d = low_supply("s_bed2", "Bedroom 2", 78, SR2, XR2, 0, 8, SWAP_NOTE + " Bottom takeoff from the trunk into the truss bay under it, a foot north in that bay to the "
               "stack head, then down the stack that used to be this room's return. Its return is now the high grille over the bedroom 3 return's old tee, see 'Bedroom 2 high return'.")
d["info"]["specs"] += [["Register", "12 x 6 in low sidewall, blades level"]]

# Study: two 6 in flex home runs from its one stack (duct balance check, 11/18/2026: one 6 in returned about 60% of the room's air).
# They come down in one hall 2 bay, cross the laundry and linen trusses west a little apart, and drop south in their own bays.
# The second run uses the route bedroom 1's return had before it moved up onto the supply trunk.
SSB, SSB2 = stud_bay(27.7, 1), stud_bay(29.0, 1)   # measured stud bays (owner, 11/20/2026); the flex runs leave from the truss bays above
XSB, XSB2 = bay(SSB), bay(SSB2)                 # the study's two low grilles east of its door (x 23.37-26.00 with casing to 26.29), the owner 11/18/2026
# bedroom 1's grilles: both east of the closet 1 pocket door's header (owner, 11/20/2026). The as-built header and its
# double jacks and kings run from x 31.16 to 37.34 (stud readings 11/20/2026, 65 in between the jacks); at x 32.0 and 33.3 the stacks ran through the
# pocket. The second stack skips the bay with the bedroom outlet at x 39.6.
XB1R = stud_bay(38.6, 2)                           # measured stud bays (owner, 11/20/2026)
XSR = bay(25.4)                                   # both runs go south side by side in this bay: the living 1 and laundry supplies fill the next two east
YSW, YBW = 19.6, 20.3
YS1, YS2 = 12.41, 13.28                           # the two runs west over the hall 2 trusses, each through its own row of web triangles (they were at 11.85 and 12.6, through the webs; 11/27/2026)
if PC_ATTIC:
    d = low_supply("s_study", "Bedroom 4 / study", 98, SSB, XSB, 1, 8, SWAP_NOTE + " " + STUDY_PC_NOTE.replace("the west register and the east low return stack were dropped",
                   "the west register and the east low return stack were dropped (11/29/2026)") + " The study's return is the high grille over the door ('Study high return').",
                   name="Supply to Bedroom 4 / study")
    d["info"]["model"] = "8 in round in the truss bay and a wall stack, about 80 CFM"
    d["info"]["specs"] = [["Airflow", "About 80 CFM for the room (M-10 has 104)"], ["Duct", "Bottom takeoff from the trunk, 8 in round about a foot north in one truss bay, 12 x 2-1/2 in wall stack"],
                          ["Register", "12 x 6 in low sidewall east of the door, blades level"], ["Damper", "Manual volume damper at the takeoff, reached from the attic"]]
else:
  r = ret("return_study", "Study return", 6,
          bend([stack_head("return_study_head", SSB, XSB, "return_study", "return_study", 6, line=1), [XSB, YS1, ZT], [XSR - 0.26, YS1, ZT], [XSR - 0.26, YSW, ZT], [XR2, YSW, ZT], [XR2, RY + 0.5, ZT], [RPX, RY + 0.5, ZT], [RPX, RY + 0.5, DECK + 0.2]]), flex=True,
          el=25, grilles=[dict(at=[SSB, 10.64, LOW], size=[14, 8], wall=N)] + ([] if PC_ATTIC else [dict(at=[SSB2, 10.64, LOW], size=[14, 8], wall=N)]))
  r["info"]["model"] = "Two low grilles, each with its own stack and 6 in round flex run"
  r["info"]["specs"] = [["Serves", "Study (low grille on its south wall, east of the door; a separate high grille over the door carries most of the air)"],
                        ["Duct", "Two 12 x 2-1/2 in wall stacks in neighbouring truss bays, each with a 6 in flex home run to the heat pump's return"],
                        ["Crosses", "The laundry, linen and bedroom 3 trusses at 6 in. No supply runs, and they stay in the trusses, off the tall south part of the attic"]]
  r["info"]["notes"] = ["The study has a low grille (owner, 11/17/2026) with a stack up the stud bay into the trusses. Two 6 in runs because one big duct "
                        "would not fit through the truss webs and a single 6 in returned only about 60% of the room's 104 CFM (duct balance check, 11/18/2026). "
                        "If the builder confirms 7 in fits the webs, one 7 in run does nearly the same job.",
                        STACK_HEAD_NOTE, "Second grille and stack (owner, 11/19/2026): the builder can move bedroom 1's door wall east, so it moved 2 ft 1 1/2 in, just far enough that the study's south wall has two stud bays for stacks, each under its own floor truss bay. The owner measured the trusses at 16 in on centre from the west wall (11/20/2026), so the stacks sit at x 28.0 and 29.4, centred under two neighbouring truss bays. The studs are 16 in on centre too, but where they fall against the trusses over this wall is not measured yet: a stack whose stud bay sits half a bay off the trusses would land on a truss. Confirm on site.", RFLEX]
  stack("return_study_stack", SSB, 10.8, "return_study", "return_study", "Bedroom 4 / study", top=CEIL + 0.03)
  if PC_ATTIC:
      r["info"]["model"] = "One low grille with its stack and a 6 in round flex run"
      r["info"]["specs"][1] = ["Duct", "One 12 x 2-1/2 in wall stack with a 6 in flex home run to the heat pump's return"]
      r["info"]["notes"].append("Since 11/29/2026 (owner): one low stack. The PC moved to the attic rack, the room's air halved, and the high return plus this stack "
                                "bring back about 93% of it with the door shut. The east stack's bay now carries the cable conduit to the rack.")
if not PC_ATTIC:
  stack("return_study_stack2", SSB2, 10.8, "return_study", "return_study2", "Bedroom 4 / study", top=CEIL + 0.03)
  ret("return_study2", None, 6, bend([stack_head("return_study2_head", SSB2, XSB2, "return_study", "return_study2", 6, line=1), [XSB2, YS2, ZT], [XSR + 0.26, YS2, ZT], [XSR + 0.26, YBW, ZT], [bay(10.7), YBW, ZT],
                                      [bay(10.7), RY - 1.3, ZT]]), flex=True, info_of="return_study", el=25)

# Bedroom 1 (duct balance check, 11/18/2026): its 138 CFM is too much for anything that fits through the truss webs, so its return
# stays out of the trusses. Two stacks rise side by side in bedroom 1's south wall to a header above the supply trunk, which lies
# against the attic side of that wall. One 10 in round then rides on top of the trunk, beside the bath exhaust main, round to the
# north attic wall, comes down onto the deck east of the trunk's west leg and runs south to the return plenum.
ZR = ZTR + 8 / 12 + 5 / 12 + 0.02                  # centre of a 10 in round lying on top of the 18 x 16 supply trunk
ZH = ZTR + 8 / 12 + 0.54 + 5 / 12 + 0.04           # centre of the header, clear above the 6 in exhaust main on the trunk
XB1B = stud_bay(39.9, 2)                                        # the second stack, in the next stud bay east. It was one bay further east (x 41.2) until the owner
                                                                # moved it west (12/10/2026) so the service feed has the first full bay by the east wall to itself; the outlet that sat in this bay moved east
XBH = (XB1R + XB1B) / 2
HBW = round((XB1B - XB1R) * 12 + 14 + 4)           # header box width (in): over both stacks
Y_RL, X_RL, Y_RN = YE + 0.31, XJ - 0.31, YN + 0.31 # the return's lane on the trunk top: south side of the east leg, west side of the jog, south side of the north leg
XRD = RP_E - 7 / 12                                # where it comes down and runs south, in line with the return plenum box
r = ret("return_bed1", "Bedroom 1 return", 10,
        [[XBH, 15.95, ZH], [XBH, Y_RL, ZH], [XBH, Y_RL, ZR], [X_RL, Y_RL, ZR], [X_RL, Y_RN, ZR], [XRD, Y_RN, ZR], [XRD, YN + 1.3, ZR], [XRD, YN + 2.3, DK], [XRD, RP_N, DK]],
        el=25, model="10 in round on top of the supply trunk")
r["info"]["specs"] = [["Serves", "Bedroom 1 (high grille on its south wall, into the header box), and the high returns of the study and bedroom 2 tee into it"],
                      ["Duct", "Header box behind the grille, then one 10 in round, about 45 ft"],
                      ["Route", "On top of the supply trunk beside the bath exhaust main, then on the deck beside the trunk to the return plenum"],
                      ["Crosses", "No trusses"]]
r["info"]["notes"] = ["Replaces a 6 in flex through the laundry and linen trusses, which returned only about half of bedroom 1's 138 CFM (duct balance check, 11/18/2026). "
                      "A duct big enough for this room cannot pass the truss webs, so it goes over the top instead: it uses no deck along the trunk, "
                      "and a strip about 10 in wide beside the trunk's west leg over bedroom 3.",
                      "Since 12/6/2026 (owner, room air mixing study) bedroom 1's grille is HIGH, on the face of the header box, where its two low stacks used to end; "
                      "the stacks now carry its supply. The north bedroom's and the study's high returns join this duct on top of the trunk.",
                      "Clearance under the roof is tightest along the north attic wall, about 5 in above the duct in this model. Confirm on site. ASSUMED size and route."]
ret("return_bed1_head", None, [HBW, 10], [[XBH, 15.3, ZH], [XBH, 15.95, ZH]], info_of="return_bed1", parent="return_bed1", el=30, room="Bedroom 1", intake=True,
    grilles=[dict(at=[XBH, 15.01, ZH], size=[30, 8], wall=N)])
for _k, _x in enumerate([XB1R, XB1B]):
    _id = "s_bed1" if _k == 0 else "s_bed1b"
    ducts.append(dict(id=_id, name=f"Supply to Bedroom 1, {'west' if _k == 0 else 'east'} register", category="HVAC supply duct", system="hvac.supply", room="Bedroom 1",
                      type="supply", shape="rect", size=[12, 6], points=[[_x, YE - 0.7, ZTR], [_x, 15.3, ZTR]], cfm=69, parent="supply_trunk", damper=True, el=70,
                      grilles=[dict(at=[_x, 15.01, LOW], size=[12, 6], wall=N)],
                      info=dict(model="12 x 6 in side takeoff into a wall stack, about 60 CFM, one of two",
                                specs=[["Airflow", "69 CFM each in M-10's units, 138 for the room"], ["Duct", "12 x 6 in boot off the trunk's north face into the 12 x 2-1/2 in wall stack"],
                                       ["Register", "12 x 6 in low sidewall, blades level"], ["Damper", "Manual volume damper in the boot, reached from the attic"]],
                                notes=[SWAP_NOTE + " The trunk lies against the attic side of this wall, so each stack takes its air straight off the trunk's side about 8 in above the deck; "
                                       "the header box above the stacks is now the room's return."])))
    ducts.append(dict(id=_id + "_stack", info_of=_id, type="supply", shape="rect", size=list(STK), points=[[_x, 15.26, LOW - 0.25], [_x, 15.26, ZTR + 0.3]]))

# Bath 2 supply comes in LOW and the exhaust stays HIGH (owner, 11/18/2026), so the boost exhaust does not pull the fresh
# supply air straight back out. A bottom takeoff from the trunk drops into hall 2's trusses, runs north in one truss bay to the
# bath 2 / hall 2 wall (an interior stud wall, not a SIP), and goes down that stud bay to a low register just east of the door.
XS2 = stud_bay(20.0, min_in=10.2)                             # the measured stud bay just east of the bath 2 door (owner, 11/20/2026): 10 3/4 in clear, so a 10 in stack
supply("s_bath2", "Bath 2", 37, 6, [[XS2, YN, DECK + 0.3], [XS2, YN, ZT], [XS2, 10.85, ZT]], dict(at=[XS2 + 0.04, 10.64, LOW], size=[10, 6], wall=N), el=60, note=
       "Low sidewall register on the south wall (owner, 11/18/2026): supply low, exhaust high on the other end of the same wall, so fresh air "
       "sweeps across the room before the exhaust takes it. Bottom takeoff from the trunk, 6 in round north in one hall 2 truss bay, then a "
       "10 x 2-1/2 in stack down the stud bay of the interior wall (the measured bay east of the door is 10 3/4 in clear, the owner 11/20/2026). The register sits east of the door and west of the vanity. ASSUMED sizes.")
ducts.append(dict(id="s_bath2_stack", info_of="s_bath2", type="supply", shape="rect", size=[10, 2.5], points=[[XS2, 10.8, LOW - 0.25], [XS2, 10.8, ZT]]))

# Bath exhaust (owner, 11/17/2026): ceiling or high wall grilles in bath 1, bath 2 and the powder room, ducted to the ERV's stale air inlet
# instead of separate fans. The run hugs the supply trunk's south side on the deck so it stays in the low, north part of the attic.
ZTOP = ZTR + 8 / 12 + 0.27                        # centre of a 6 in round lying on top of the 18 x 16 supply trunk
EX = DECK + 0.25                                  # centre of a 6 in round lying on the deck
ENOTE = ("ERV pickup grille: the ERV pulls 20 CFM from it continuously and more on boost, from a timer by the door. There is no separate bath fan (owner, 11/19/2026). "
         "Allowed by the Ohio residential code (4101:8-15-01, sections 1501.1 and 1505.4.4) because the ERV discharges outdoors. Duct sizes and route are ASSUMED. "
         "The pickup is a round adjustable exhaust valve, not a rectangular grille (owner, 12/3/2026): turning its centre cone sets the airflow from inside the room, "
         "so each bathroom is balanced to 20 CFM at the valve and there is no separate balancing damper up in the attic. Metal, same size as the duct.")
def exhaust(id, name, dia, points, grilles=None, note=None, info_of=None, room=None):
    d = dict(id=id, category="Ventilation", system="hvac.exhaust", type="exhaust", shape="round", size=dia, points=points)
    if info_of: d["info_of"] = info_of
    else:
        d.update(name=name, room=room, info=dict(model=f"{dia} in round exhaust", notes=[note] if note else []))
    if grilles: d["grilles"] = grilles
    ducts.append(d)
XE1 = bay(39.7)
Y_EL, X_EL, Y_EN = YE - 0.48, XJ + 0.48, YN - 0.48  # the exhaust main's lane on the trunk top: the other side from the bedroom 1 return
YE1 = 28.9                                        # grille between the bench and the rain head: at y 30.0 it lapped over the head's ceiling flange and the shower light (clash_audit 11/27/2026)
exhaust("ex_bath1", "Bath 1 exhaust", 6, [[XE1, YE1, ztop(6)], [XE1, 17.8, ztop(6)], [XE1, 17.8, EX]], room="Bath 1",
        grilles=[dict(at=[XE1, YE1, CEIL - 0.02], size=[8, 8], valve=6)], note=ENOTE + " Runs north in one loft floor truss bay, east of the family supply drop, then up onto the deck. "
        "The grille sits about 11 in north of the rain head, over the wet zone.")
# Master toilet room pickup (owner, 12/6/2026: the ERV should pull from the toilet as well as the shower). The water closet is its own
# room behind a pocket door (x 31.58 to 38.12, y 29.41 to 32.82), so it gets its own 20 CFM valve over the front of the bowl.
# Owner, 12/6/2026 evening: branch it off the exhaust main and head straight south down through the deck, so nothing lies on the attic
# deck's walkway. It tees off the top of the main, hops over the bedroom 1 return, drops down the supply trunk's south face through
# the deck and runs south in the loft floor truss bay beside the toilet. That bay also holds the closet 1 supply where it leaves the
# trunk (a 6 in), so the two share it side by side: the closet supply 2 in west of the bay centre, this 4 in about 3-1/2 in east.
# (Crossing the loft floor trusses east to the shower's run is blocked by the 8 in family supply in bay 37.32.)
XWC, YWC = round(bay(33.3) + 0.30, 3), 31.1       # east side of the bay just east of the toilet, over the front of the bowl (toilet centre x 32.75, y 31.1)
YWC_DN = round(YS + 2 / 12 + 0.03, 3)             # down the supply trunk's south face
ZWC_HI = round(ZTR + 8 / 12 + 10 / 12 + 2 / 12 + 0.05, 3)   # over the 10 in bedroom 1 return on the trunk top
exhaust("ex_bath1_wc", "Master toilet exhaust", 4, [[XWC, YWC, ztop(4)], [XWC, YWC_DN, ztop(4)], [XWC, YWC_DN, ZWC_HI], [XWC, Y_EL, ZWC_HI], [XWC, Y_EL, ZTOP + 0.2]], room="Bath 1",
        grilles=[dict(at=[XWC, YWC, CEIL - 0.02], size=[6, 6], valve=4)], note=ENOTE + " The master toilet room has a door of its own, so it gets its own pickup "
        "as well as the one over the shower (owner, 12/6/2026). 4 in round: a tee on top of the 6 in exhaust main, up and over the bedroom 1 return beside it, "
        "straight down the supply trunk's south face and through the attic deck, then about 14 ft south in the loft floor truss bay beside the toilet, sharing that bay "
        "with the closet supply for its first 2 ft. Nothing runs along the deck, so the attic walkway south of the trunk stays clear (owner, 12/6/2026). "
        "Set to 20 CFM like the other valves. On boost it gets about 45 to 50 of the ERV's 210, and the master bath about 95 "
        "between its two valves. 4 in at 50 CFM is about 570 ft per minute, quiet. ASSUMED route.")
XE2 = 21.9                                        # east end of the south wall, over the toilet and vanity, away from the low supply
exhaust("ex_bath2", "Bath 2 exhaust", 6, [[XE2, 10.62, ZTOP], [XE2, Y_EN, ZTOP]], room="Bath 2",
        grilles=[dict(at=[XE2, 10.64, ZTOP], size=[8, 8], wall=N, valve=6)], note=ENOTE + " High on the east end of the bath 2 south wall, through the attic wall and into the main on top of the supply trunk. "
        "It was right beside the supply; the supply now comes in low at the west end of the same wall (owner, 11/18/2026).")
PWX, PWY = bay(7.2), 32.2                               # powder room exhaust grille, over the toilet, about 4 ft from the supply by the door (owner, 11/18/2026)
PWR_X, PWR_Y, PWX_Y = 4.9, HP_S + 2.75, HP_S + 2.2 # its riser: beside the ERV, south of the heat pump's 30 in service space; it crosses overhead just north of the fresh air riser (12/30/2026)
exhaust("ex_powder", "Powder exhaust", 4, [[PWX, PWY, ZT], [PWX, PWY, EX - 0.08], [PWR_X, PWY, EX - 0.08], [PWR_X, PWR_Y, EX - 0.08], [PWR_X, PWR_Y, ERV_Z], [PWR_X, PWX_Y, ERV_Z], [ERV_XS + 0.1, PWX_Y, ERV_Z]], room="Powder",
        grilles=[dict(at=[PWX, PWY, CEIL - 0.02], size=[6, 6], valve=4)], note=ENOTE + " Comes up through the deck, runs along it and rises into the main just before the ERV.")
# Litter box exhaust (owner, 11/20/2026): the cat's litter box lives in the utility room, so a small duct off the ERV's stale air side pulls
# a slow, steady 20 CFM out of the room, and the smell goes outdoors. Kept as short as it can be (owner, 11/20/2026: the grille can sit at the back of the room, the box can go
# anywhere near it, the make up air comes under the door and through a cat flap): a 4 in tee off the side of the bath exhaust main where
# it crosses the heat pump, 2 ft east through the flow limiter, then straight down through the deck and one truss bay to a ceiling grille
# at the north end of the room, beside the pressure tank. The litter box sits just east of it against the north wall.
LGX = round(CFG["floor_trusses"]["grid_x0"] + 4.5 * CFG["floor_trusses"]["spacing_in"] / 12, 3)   # the drop: mid bay between the 5th and 6th trusses from the west wall (16 in grid, measured)
LRY = 23.15                                        # clear of the return plenum (x 5.7), north of the return trunk (y 23.38)
LIT_CFM = 20
LNOTE = (f"A slow, steady {LIT_CFM} CFM pulled out of the utility room, all the time, from a ceiling grille next to the litter box, so the smell goes outdoors with the bath air "
         "(owner, 11/20/2026, after a video where a small ERV pickup at a litter box kept the room from ever smelling). "
         "The utility room is given about 18 CFM of supply (M-10) and has a solid door with a cat flap, so pulling 20 out keeps it slightly under suction: a little air comes in "
         "under the door and through the flap, and none leaves the room any other way. The room has no transfer grille (owner, 12/3/2026).")
LTX = ERV_XS + 4 / 12 + 0.02                      # the side of the 8 in bath exhaust main where it crosses over the heat pump
exhaust("ex_litter", "Litter box exhaust", 4, [[LGX, LRY, CEIL], [LGX, LRY, ERV_Z], [LTX, LRY, ERV_Z]], room="Utility", note=LNOTE,
        grilles=[dict(at=[LGX, LRY, CEIL - 0.02], size=[6, 6])])
_lx = ducts[-1]
_lx["cfm"] = LIT_CFM
_lx["info"].update(model=f"4 in round exhaust, {LIT_CFM} CFM continuous, from a 6 x 6 in ceiling filter grille by the litter box", specs=[
    ["Airflow", f"Held at {LIT_CFM} CFM, on the continuous setting and on boost, by a constant airflow regulator in the duct (owner, 11/20/2026)"],
    ["Pickup", "6 x 6 in ceiling grille at the north end of the room, just east of the pressure tank and about 1 ft from the litter box. A washable filter behind it keeps litter dust out of the ERV"],
    ["Duct", "4 in round: straight up through one truss bay and the deck, about 3-1/2 ft, then 2 ft west through the flow limiter"],
    ["Into", "The side of the 8 in bath exhaust main where it crosses over the heat pump, about 6 ft before the ERV"],
    ["Limiter", f"4 in constant airflow regulator, {LIT_CFM} CFM, right before the drop. No hand damper to set"]])
_lx["info"]["notes"] += [
    "Pickup trade off: a grille up at the ceiling clears the room rather than catching the smell at the box, so with the door shut the room itself can smell a little "
    "for a while after the cat uses it; nothing escapes to the rest of the house because the room is under suction. The closer the box is to the grille the better. "
    "If that is not enough, a low grille right behind the box catches the smell at the source (the first version of this duct did that with a stack in the north wall).",
    "Sizing: the video's pickup was about 5 CFM, a computer fan's worth. 20 CFM is used here so the room stays under suction against its supply, about 2 air changes an hour "
    "in this room. If the room's supply is ever cut back, swap the insert for a 15 CFM one. At 20 CFM a 4 in duct is quiet (about 230 ft per minute).",
    "ERV balance: the three bath grilles keep their 20 CFM each (the code minimum), so the ERV's continuous setting goes up from about 65 to 80 CFM, which "
    "also brings in 80 CFM of fresh air (about 75 is the house's ventilation need). No bath grille needs trimming. "
    "On boost every branch would rise together and a plain damper would let this one take roughly 50 of the unit's 210 CFM. "
    "The constant airflow regulator holds it at 20 whatever the fan does, so the bathrooms keep their full boost, about 190 (owner, 11/20/2026: limit the utility room draw to something reasonable).",
    "An ERV core hands some moisture back to the incoming air and a trace of odour can ride along with it. At 20 CFM out of 80, diluted with the bath air, that should not be noticeable. "
    "If it ever is, this branch can be split off to its own small fan and wall cap.",
    "Clash checks: the drop is in one truss bay and crosses no trusses. ASSUMED route and position."]
_lx["info"]["placement"] = "Utility room ceiling, north end between the pressure tank and the litter box, up into the attic over the heat pump's north east corner."
LD_X = (LTX + LGX) / 2                            # flow limiter on the short attic run, between the tee and the drop, over the return plenum
items.append(dict(id="litter_flow_limiter", name="Litter box exhaust flow limiter", category="Ventilation", system="hvac.exhaust", room="Attic", layer="ducts",
    builder="flow_regulator", size=[4, 6], at=[LD_X, LRY, ERV_Z - 2 / 12 - 0.15 / 12], facing=90,
    info=dict(model=f"4 in constant airflow regulator, {LIT_CFM} CFM (for example Aldes CAR-II), in a short galvanized sleeve", price=PRICE_PRIVATE,
        specs=[["Holds", f"{LIT_CFM} CFM through the litter box exhaust whether the ERV is on continuous or boost"],
               ["How", "A spring loaded flap inside closes down as the suction rises, so the airflow stays put. No setting or balancing"],
               ["Works across", "About 0.2 to 0.8 in of water of suction (check the maker's sheet). Below that it passes a little less than its rating, which is fine on the low setting"],
               ["Reach", "From the attic deck at the heat pump's north east corner, about 2-1/2 ft up, over the return plenum. Slides out of its sleeve for a look or a swap"]],
        notes=["The owner, 11/20/2026: limit how much air the litter box exhaust pulls from the utility room to something reasonable. This replaces the hand damper, "
               "which only set the flow at one fan speed: on boost the branch would have taken about 50 CFM. The model and exact flow ratings are to be confirmed when ordering. ASSUMED position.",
               "Install it with the arrow in the direction of airflow (toward the ERV)."],
        placement="Attic, on the litter box exhaust between the bath exhaust main and the drop to the utility room.")))
LB = [24, 12, 18]                                  # a large open high sided litter box, W x H x D in (generic, for scale)
LBX = 6.62 + 0.3 + LB[0] / 24                      # just east of the pressure tank (east edge x 6.62), as close to the grille as it fits
items.append(dict(id="litter_box", name="Cat litter box", category="Pets", system="household", room="Utility", layer="storage",
    builder="litter_box", size=LB, at=[round(LBX, 3), UN + 2 / 12, 0], facing=180, mat=[26, 16],
    info=dict(model="Large open litter box with high sides, about 24 x 18 x 12 in, on a litter mat (generic, for scale)",
        specs=[["Where", "Utility room north wall, right beside the pressure tank, 2 in off the wall, about 3 ft west of the hall door"],
               ["Exhaust", f"The ceiling exhaust grille is about 1 ft west of it, pulling {LIT_CFM} CFM to the ERV"],
               ["Cat's way in", "The flap in the utility room door"]],
        notes=["Placeholder for where the cat's litter box goes (owner, 11/20/2026: it can go anywhere, the air comes in under the door and through the cat flap). "
               "Shown as close to the exhaust grille as it fits, which helps: the nearer the box is to the grille, the less the room smells. It stays out of the walkway "
               "from the door to the tanks and the manifolds and away from the water heater."],
        placement="Utility room, against the north wall, beside the pressure tank.")))
ZTOP8 = ZTR + 8 / 12 + 4 / 12 + 0.02              # centre of an 8 in round lying on top of the trunk
YE_RISE = 17.34                                   # the 6 in riser stands just clear of the trunk's south face (17.063)
# Where the 6 in main grows to 8 in: west of the north bedroom's high return boot, which bridges over the main. The 8 in used to start at
# the hall bath and ran 1-3/4 in into that boot (final check, 12/30/2026); 6 in clears it by about 1/4 in, as it does under the study's boot.
XE8 = 7.35
MNOTE = ("Collects the bathroom exhausts (bath 1 shower and toilet room, bath 2, powder). It rides on top of the supply trunk all the way from bath 1's riser, on the side away from the bedroom 1 return, "
         "down to the heat pump, crosses over the heat pump's top and goes straight into the ERV's stale air inlet, so it takes no floor space (owner, 11/18/2026). "
         "It is 6 in until it is past the north bedroom's return boot, which it has to fit under, and 8 in from there to the ERV (final check, 12/30/2026: the 8 in used to start at the hall bath and ran into that boot). "
         "On boost the 6 in part carries about 140 CFM at 730 ft per minute and costs the ERV about 0.02 in of water, which it has to spare. "
         "It crosses no trusses. It reduces to the ERV's 6 in port at the unit. ASSUMED route and size.")
exhaust("ex_main", "Bath exhaust main", 6, [[XE1, 17.8, EX], [XE1, YE_RISE, EX], [XE1, YE_RISE, ZTOP], [XE1, Y_EL, ZTOP], [X_EL, Y_EL, ZTOP], [X_EL, Y_EN, ZTOP], [XE8, Y_EN, ZTOP]], note=MNOTE)
exhaust("ex_main_w", None, 8, [[XE8, Y_EN, ZTOP8], [XE8 - 0.35, Y_EN, ZTOP8], [ERV_XS, Y_EN, ZTOP8], [ERV_XS, HP_N - 2.5, ZTOP8], [ERV_XS, HP_N - 2.5, ERV_Z], [ERV_XS, ERV_P1[1], ERV_Z], [ERV_XS, ERV_P1[1], ERV_TOP]], info_of="ex_main")
# Heat pump water heater air (owner, 11/18/2026): the utility door stays solid, so the water heater's intake and exhaust are both
# ducted up into the attic, which is inside the SIP roof. Rheem allows any size room when both are ducted and says never to tie
# the unit into other ductwork. Both rise straight up in the truss bay over the tank, north to south of each other, and come out on open deck
# in the corner between the return plenum and the return trunk. Each ends in an elbow, pointing apart (owner, 11/18/2026).
HPWH_TOP = 74.2 / 12
WH_DUCT_X = bay(WH_X)                             # the truss bay over the tank (16 in trusses, 11/20/2026)
for k, (nm, yy, tail) in enumerate([("intake", WH_CY - 0.15, [[WH_DUCT_X, WH_CY - 0.15, DECK + 1.0], [WH_DUCT_X + 0.8, WH_CY - 0.15, DECK + 1.0]]),
                                   ("exhaust", WH_CY + 0.62, [[WH_DUCT_X, WH_CY + 0.62, DECK + 0.4], [WH_DUCT_X, WH_CY + 3.6, DECK + 0.4]])]):
    ducts.append(dict(id=f"hpwh_{nm}", name=f"Water heater {nm} duct" if k == 0 else None, category="Hot water", system="plumbing.dhw.air", type="exhaust",
        shape="round", size=8, flex=True, room="Utility",
        points=[[WH_DUCT_X, yy, HPWH_TOP + 0.05]] + tail,
        **({"info": dict(model="8 in insulated flex, Rheem duct kit (SP20889 flex, SP20890 elbows, SP17829 outlet adaptor)",
                         specs=[["Intake", "Top of the water heater up through the deck to an elbow facing east, 1 ft up"], ["Exhaust", "Up through the deck, then an elbow and 3 ft along the deck, so the cold air leaves about 4 ft from the intake and points away from it"],
                                ["Limit", "125 ft equivalent, intake plus exhaust; each elbow counts 5 ft"]],
                         notes=["Rheem: 'DO NOT connect this water heater to existing duct work; it must be ducted separately from other appliances.'",
                                "Insulated because the exhaust air is cold and would sweat. The newest Rheem manual uses a 10 in exhaust collar; 8 in shown. Route ASSUMED."])}
           if k == 0 else {"info_of": "hpwh_intake"})))
for d in ducts:
    if d.get("name", 1) is None: d.pop("name")

# Study high return (owner, 11/18/2026: good circulation with the door shut). Bedroom 1's return rides the trunk top about a foot
# behind the study's door wall, so a high grille in that wall and a short flat boot over the bath exhaust main land straight on it.
XSH = 25.6
ZSH = ZTOP + 3 / 12 + 0.02 + 2 / 12               # centre of a 4 in tall boot, clear above the 6 in exhaust main
ret("return_study_high", "Study high return", [20, 4], [[XSH, 10.6, ZSH], [XSH, Y_RN - 0.3, ZSH]], parent="return_bed1", room="Bedroom 4 / study", intake=True, el=65,
    grilles=[dict(at=[XSH, 10.62, ZSH], size=[22, 4.5], wall=N)], model="22 x 4-1/2 in grille and flat boot into the bedroom 1 return",
    note="A high grille at the top of the study's door wall. A flat 20 x 4 in boot behind the grille about 1 ft long passes over the bath exhaust main and into the side of the 10 in "
         "bedroom 1 return on top of the supply trunk. No trusses and no stud bay, so it carries most of the study's air; the low grille and its two 6 in runs stay. "
         "Warm air from the computers collects under the high side of the ceiling, right where this grille is. The roof is about 1 in above the boot in this model: "
         "if it does not fit, drop the exhaust main down the trunk's north face for 2 ft here. An outlet in the attic beside it would make an inline fan easy to add later. ASSUMED.")

# Bedroom 2 high return (owner, 12/6/2026): where its high supply register was, built like the study's high return: a flat boot
# over the bath exhaust main into the side of the bedroom 1 return on top of the supply trunk.
ret("return_bed2", "Bedroom 2 high return", [20, 4], [[8.5, 10.6, ZSH], [8.5, Y_RN - 0.3, ZSH]], parent="return_bed1", room="Bedroom 2", intake=True, el=65,
    grilles=[dict(at=[8.5, 10.62, ZSH], size=[22, 4.5], wall=N)], model="22 x 4-1/2 in grille and flat boot into the bedroom 1 return",
    note="High on the north bedroom's south wall, where its supply register was until 12/6/2026 (owner, after the room air mixing study: supply low, return high). "
         "A flat 20 x 4 in boot about 1 ft long passes over the bath exhaust main and into the side of the 10 in bedroom 1 return on top of the supply trunk, "
         "like the study's. ASSUMED size.")

# Range hood (owner, 11/20/2026): out the side of the house, high, tucked under the roof, and designed to the advice in the
# video he picked (https://www.youtube.com/watch?v=Qs4wis82NAE). The hood itself (make_house.py, [kitchen.hood]) is a wide, deep,
# low white oak box hemmed in by the oven tower and a south cheek. A power pack insert with a heat sensor sits at the top of it
# and turns itself on whenever the cooktop is hot, so it gets used every time. 8 in duct up the chimney enclosure, one elbow just
# under the ceiling, straight out the west SIP wall to a wall cap under the 12 in rake overhang.
# Code (Ohio Residential Code 4101:8-15-01, eff. 7/1/2019): 1503.3 its own duct to the outdoors, smooth, air tight, backdraft
# damper, never into an attic or soffit (also 1501.1); 1503.4 galvanized, stainless or copper; 1504.3 opening 3 ft from operable
# windows and doors, 10 ft from mechanical intakes. 1503.6 makeup air above 400 CFM applies only with a fuel burning appliance
# that is not direct vent inside the house, and this house is all electric. The owner asked for makeup air anyway (11/21/2026): see "Makeup air" below.
RF = CFG["roof"]; KH = CFG["kitchen"].get("hood", {})
def roof_under_s(y):                               # underside of the low (south) roof SIP at y; on the west wall this is also the underside of the rake overhang
    return RF["south_wall_height"] + (CFG["house"]["depth_y"] - y) * RF["south_pitch"] / 12
def ftin_(v): return f"{int(v)} ft {round((v - int(v)) * 12)} in"
WALL_X = CFG["house"]["ext_wall_thickness"]
HX, HY = WALL_X + 0.6, 47.0                        # duct centre: in the chimney enclosure (14-3/8 in deep off the west wall), over the cooktop's centre
HOOD_TOP = 3.0 + KH.get("above_counter_in", 27) / 12 + KH.get("box_height_in", 24) / 12 - 0.06 - 0.02   # underside of the hood's stainless top
if __import__("os").environ.get("HOOD_INSERT_TOP"): HOOD_TOP = float(__import__("os").environ["HOOD_INSERT_TOP"])   # renders of the shorter stainless shells
PP = [21.375, 10.5625, 11.4375]                    # Broan PM600SSV power pack, W x H x D in
HZ = 10.95                                         # centre of the duct through the wall: its top is about 6 in under the roof, clear of the SIP top plate
PP_D = 0.12                                        # power pack's back, out from the wall face
HSTYLE = __import__("os").environ.get("HOOD_STYLE") or KH.get("style", "doors")
if HSTYLE == "doors_func":
    # Working cabinet over a slim band (owner, 11/20/2026): power pack at the back of the band, bottom 24 in over the cooktop,
    # 8 in round straight up into a chase at the back of the cabinet, one elbow, out the wall.
    HOOD_TOP = 3.0 + 24 / 12 + 0.04 + PP[1] / 12
    HZ = round(HOOD_TOP + 0.25 + (HX - WALL_X) * 0.85, 2)
if HSTYLE == "shelf_box":
    # Shelf hood (owner 11/21/2026): power pack against the wall, faceplate flush with the shelf underside 30 in over the cooktop glass
    PP_D = 0.12
    HX = WALL_X + PP_D + PP[2] / 24
    HOOD_TOP = 3.0 + 0.035 + 30 / 12 - 0.015 + PP[1] / 12
    HZ = round(HOOD_TOP + 0.25 + (HX - WALL_X) * 0.85, 2)
WRAP_V = str(__import__("os").environ.get("HOOD_WRAP") or KH.get("wrap_variant", 1))
if HSTYLE == "shelf_wrap":
    # Wraparound shelf hood (owner 11/21/2026): as shelf_box, power pack against the wall in the deep part of the shelf
    PP_D = 0.12
    HX = WALL_X + PP_D + PP[2] / 24
    HOOD_TOP = 3.0 + 0.035 + 30 / 12 - 0.015 + PP[1] / 12
    HZ = round(HOOD_TOP + 0.25 + (HX - WALL_X) * 0.85, 2) if WRAP_V != "2" else round(HOOD_TOP + 0.5, 2)   # 2: about 2 in adapter and damper, then a flat elbow
if HSTYLE == "doors_flush":
    # Doors level with the oven tower's; the power pack drops into the cabinet floor (HOOD_LIP in adds a lip below)
    _K = CFG["kitchen"]
    _DB = _K.get("oven_face_bottom", 1.22) + _K.get("oven_face_height_in", 50.75) / 12 + 0.02
    PP_D = KH.get("insert_setback_in", 1.44) / 12  # back of the power pack off the wall
    HX = WALL_X + PP_D + PP[2] / 24
    HOOD_TOP = _DB - 0.015 + PP[1] / 12            # faceplate flush with the stainless underside (owner 11/20/2026), recessed inside any lip
    HZ = round(HOOD_TOP + 0.25 + (HX - WALL_X) * 0.85, 2)
if HSTYLE == "farmhouse":
    # Farmhouse hood with no chimney (owner, 11/20/2026). The PM600SSV takes 8 in round duct vertical only (horizontal discharge
    # is 3-1/4 x 10 only, install guide p. 9), so: power pack centred front to back over the burners, its bottom 1/2 in above the
    # beam's underside (30 in over the cooktop), 8 in round straight up off the damper, one elbow inside the plaster, out the wall.
    PP_D = 0.52
    HX = WALL_X + PP_D + PP[2] / 24
    HOOD_TOP = 3.0 + 30 / 12 + 0.04 + PP[1] / 12
    HZ = round(HOOD_TOP + 0.25 + (HX - WALL_X) * 0.85, 2)   # about 3 in collar, then the elbow's turn
CAP = [12, 12, 7]                                  # 8 in wall cap with a damper, W x H x D in (ASSUMED)
if HSTYLE == "shelf_wrap" and WRAP_V == "2": CAP = [14, 7, 5]   # 3-1/4 x 10 in wall cap with a damper (ASSUMED)
CAP_Z = HZ - CAP[1] / 24
assert CAP_Z + CAP[1] / 12 < roof_under_s(HY + CAP[0] / 24) - 1 / 12, "wall cap hits the rake overhang"
VIDEO = ["Video the owner picked: kitchen hood design", "https://www.youtube.com/watch?v=Qs4wis82NAE"]
exhaust("ex_hood", "Range hood duct", 8, [[HX, HY, HOOD_TOP], [HX, HY, HZ], [-0.06, HY, HZ]], room="Kitchen",
        note="8 in smooth galvanized duct from the top of the power pack, up the chimney enclosure, one elbow just under the ceiling, then straight west through the "
             "SIP wall to the wall cap under the rake overhang. 8 in, not 6 in: the video's point that a 6 in duct chokes the real airflow, and the PM600SSV only "
             "reaches its top speed on 8 in. A range hood may not connect to the ERV or the return: the Ohio residential code (1503.3) requires its own smooth, "
             "air tight metal duct to the outdoors with a backdraft damper, and never into an attic or soffit. Where it passes the wall: a galvanized sleeve "
             "through the SIP, the foam cut back and sealed with the SIP maker's sealant and tape, the hole clear of the top plate and panel splines, and the "
             "sleeve flashed into the rain screen wrap behind the siding. Insulspan should confirm the hole and its spot.")
if HSTYLE == "shelf_wrap" and WRAP_V == "2":      # 3-1/4 x 10 in adapter on top of the unit (Broan guide p. 5, 11), a flat elbow, straight out the wall
    ducts[-1].update(shape="rect", size=[10, 3.25], points=[[HX, HY, HOOD_TOP], [HX, HY, HZ], [-0.06, HY, HZ]])
    ducts[-1]["info"]["model"] = "3-1/4 x 10 in rectangular exhaust"
    ducts[-1]["info"]["notes"] = ["3-1/4 x 10 in galvanized duct off the PM600SSV's rectangular adapter on top of the unit, a flat elbow, straight west through the "
        "SIP wall to a wall cap. Keeps the box over the shelf low, but moves less air than 8 in round (the video and Broan's top speed want 8 in). "
        "Same code rules as the round duct: its own smooth metal duct to the outdoors with a backdraft damper."]
ducts[-1]["info"]["specs"] = [["Duct", "8 in round, smooth galvanized, one elbow, about 6 ft"], ["Wall", f"West wall, centre {ftin_(HZ)} up, through the 6-1/2 in SIP"],
                              ["Outside", "8 in wall cap with a damper, under the rake overhang"]]
ducts[-1]["info"]["links"] = [VIDEO]
if HSTYLE == "shelf_wrap" and WRAP_V == "2":
    ducts[-1]["info"]["specs"] = [["Duct", "3-1/4 x 10 in, galvanized, one flat elbow, about 1-1/2 ft"], ["Wall", f"West wall, centre {ftin_(HZ)} up, through the 6-1/2 in SIP"],
                                  ["Outside", "3-1/4 x 10 in wall cap with a damper"]]
items += [
 dict(id="hood_insert", name="Range hood power pack", category="Ventilation", system="hvac.exhaust", room="Kitchen", layer="appliances",
      builder="power_pack", size=PP, at=[WALL_X + PP_D, HY, round(HOOD_TOP - PP[1] / 12, 3)], facing=90,
      info=dict(model="Broan Elite PM600SSV power pack insert with SmartSense (suggested, not bought)", price=PRICE_PRIVATE,
        specs=[["Airflow", "HVI certified, up to about 600 CFM on 8 in duct (650 max blower), 4 speeds"], ["Noise", "0.5 sone on normal speed"],
               ["Auto", "SmartSense: an infrared sensor watches the cooktop, turns the fan on, sets its speed and turns it off"],
               ["Filter", "Hybrid baffle, dishwasher safe"], ["Duct", "8 in round up (also 6 in, or 3-1/4 x 10)"], ["Height", "24 in minimum over the cooktop"],
               ["Size", "21-3/8 W x 10-9/16 H x 11-7/16 D in"]],
        links=[["Broan PM600SSV", "https://broan-nutone.com/en-us/product/rangehoods/pm600ssv"],
               ["Spec sheet", "https://www.broan-nutone.com/getmedia/1c978a98-1157-487e-b676-739b3a1f9407/Spec_Sheet_PM600SSV_en_fr_2.pdf"], VIDEO],
        notes=["Picked to the video's advice (owner, 11/20/2026): the SmartSense unit the video shows, so the hood runs every single time someone cooks; "
               "HVI certified airflow and noise, not 'equivalent CFM'; very quiet on normal. The video's catch: high speed is loud because 600 CFM squeezes through "
               "a small screened grille. The big hood box around it is the fix: it holds the smoke so normal speed has time to catch it.",
               "The fan sits inside the hood, so the duct ends at a plain wall cap outside. A remote exterior blower would be quieter on high, but it loses the "
               "heat sensor that makes the hood run on its own.",
               "Makeup air (owner, 11/21/2026): a 10 in outdoor air duct with a Broan MD10TU motorized damper and an inline fan starts whenever this hood pulls hard, "
               "and feeds the air into the heat pump's return, so it is filtered and conditioned with the house air (owner, 12/3/2026). Ohio only requires it over 400 CFM when a fuel burning appliance is inside (1503.6), and this house is all "
               "electric, so it is there because the house is so tight, not for code. See the Makeup air damper card.",
               "Other HVI listed choices: Broan PM400SSV (450 CFM, 0.5 to 1 sone, 10 minute delay off, 6 in duct only) or Broan PMA400SS (400 CFM, 1 sone, Energy Star)."],
        placement="At the top of the hood box, centred over the cooktop, its outlet straight under the chimney.")),
 dict(id="hood_cap", name="Range hood wall cap", category="Ventilation", system="hvac.exhaust", room="Exterior", layer="mechanical",
      builder="wall_cap", size=CAP, at=[-0.07, HY, round(CAP_Z, 3)], facing=270,
      info=dict(model="8 in wall cap with a spring or gravity damper, black, for range hoods (ASSUMED)",
        specs=[["Height", f"Centre {ftin_(HZ)} up, top about {round((roof_under_s(HY) - CAP_Z - CAP[1] / 12) * 12)} in under the roof"], ["Duct", "8 in"],
               ["Damper", "Built in, closes when the fan is off"]],
        notes=["Out the side of the house instead of through the roof (owner, 11/20/2026), high on the west wall and tucked under the 12 in rake overhang, straight out from the hood.",
               "Code check (Ohio residential code 4101:8-15-01): the roof is an unvented SIP roof with no soffit vents, so nothing can draw the exhaust back in at the eave, "
               "and 1501.1 only bars discharging INTO an attic, soffit or ridge vent; a wall opening under an overhang is fine. It is about 6 ft from the kitchen door "
               "(3 ft required from operable doors and windows), about 8-1/2 ft from the kitchen window round the corner, and about 13 ft from the ERV's outdoor air "
               "intake on the same wall (10 ft required). It blows down, away from the path to the kitchen door (303.5.2: not onto walkways).",
               "Expect some grease film on the siding and the underside of the overhang over the years; the black trim hides it. Pick one whose louvre can be cleaned "
               "(303.6 wants 1/4 to 1/2 in openings on exhaust outlets). A cap with a fine bug screen would clog with grease."],
        placement="West wall, high, under the rake overhang, straight out from the cooktop.")),
]
if HSTYLE == "shelf_wrap" and WRAP_V == "2":
    _cap = items[-1]["info"]
    _cap["model"] = "3-1/4 x 10 in wall cap with a damper, black, for range hoods (ASSUMED)"
    _cap["specs"] = [["Height", f"Centre {ftin_(HZ)} up"], ["Duct", "3-1/4 x 10 in, about 1 ft from the unit to the inside face of the wall, then 6-1/2 in of SIP and the siding"],
                     ["Damper", "Built in, closes when the fan is off"]]


# ------------------------------------------------------------------ makeup air for the range hood (owner, 11/21/2026: "add a makeup air with a damper to the plan")
# The ERV is balanced, so it gives nothing back for what the hood blows out. In a house this tight a 600 CFM hood would pull the whole
# house under suction instead. A 10 in outdoor air duct, closed by a motorized damper, with an inline fan, all started by the hood:
#   the ERV's fresh air hood on the west wall, made 12 in and shared through a wye just inside (owner, 11/21/2026: no second hole;
#   12.5 ft from the ERV exhaust hood (10.8 until 12/11/2026), 13.3 ft from the range hood cap: both over the 10 ft 1504.3 / Broan asks for). The fresh air hood is the south one
#   of the two ERV holes, at the pantry (owner, 11/22/2026: swap intake and exhaust so the shared intake duct is shorter), so the makeup air
#   12/3/2026 (owner): the makeup air now goes into the RETURN side, not the kitchen supply duct. It runs east from the shared hood
#   (fan and damper there, easy to reach over the pantry), turns north east of the ERV and drops into the top of the main return trunk
#   just before the return plenum. The heat pump filters it and, when it is heating or cooling, conditions it before any room sees it.
#   No separate filter cabinet and no backdraft damper any more: the heat pump's own MERV 13 filter does the first job and there is no
#   supply pressure to push backward on the return side. Everything is above the attic deck, so no truss is crossed.
MUA_D = 10                                         # in. 600 CFM is about 1,100 ft per minute in 10 in round
def roof_under_n(y): return CFG["roof"]["north_wall_height"] + y * CFG["roof"]["north_pitch"] / 12 - 0.9
MUA_Y0 = HP_S + 2.0 + 24.8 / 12 + 2.05                              # shares the ERV's fresh air opening (owner, 11/21/2026: no second hole in the wall); same y as OA_Y below.
                                                   # The south hole, by the pantry (owner, 11/22/2026: swapped with the exhaust so this duct is shorter)
ERV_EX_Y = MUA_Y0 - 12.5                           # the ERV exhaust hood, 12.5 ft north, over bedroom 3's attic (where the fresh air hood was until 11/22/2026).
                                                   # Moved 1.7 ft north from 10.8 (owner, 12/11/2026): at y 22.88 it came through the wall on the posts and header that
                                                   # carry wall B's LVL roof beam and on the SIP screw column into them (u 22.64); now it is a clear panel field
                                                   # about 1 ft north of that framing
SH_D = 12                                          # shared intake: 12 in hood and stub, about 870 ft per minute with the ERV (80) and the makeup air (600) both running
SH_Z = 13.9                                        # centre of the shared stub through the wall and of the makeup air run straight off it; the insulated ERV intake (centre 12.76) passes under it
SH_X = WALL_X + 0.1                                # the wye, just inside the wall
MUA_X = WALL_X + 0.6                               # along the west wall, insulated duct about 1 in off the wall
MUA_Z = SH_Z                                       # level with the shared hood: the run leaves the wye straight east (12/3/2026)
MUA_YE = MUA_Y0                                    # east run: straight off the shared hood, along the clerestory wall, level
MUA_XR = 6.4                                       # the turn north: east of the ERV and the powder room exhaust riser, west of the water heater ducts
MUA_YR = RY + 0.9                                  # the drop into the top of the main return trunk, 5 in inside its south edge, about 8 in before the return plenum
MUA_CFM = 600
assert roof_under_n(MUA_Y0) - MUA_Z > (MUA_D / 2 + 2) / 12, "makeup air duct hits the north roof at the intake"
assert MUA_Y0 - ERV_EX_Y >= 10 and HY - MUA_Y0 > 10, "fresh air intake within 10 ft of an exhaust outlet"
assert MUA_Y0 + 17 / 24 < CFG["roof"]["clerestory_wall_y"], "shared intake hood runs past the clerestory corner"
ducts.append(dict(id="fresh_air_shared", info_of="mua", type="erv", shape="round", size=SH_D, points=[[-0.05, MUA_Y0, SH_Z], [SH_X, MUA_Y0, SH_Z]]))
MUA_PTS = [[SH_X, MUA_Y0, SH_Z], [MUA_XR, MUA_YE, MUA_Z], [MUA_XR, MUA_YR, MUA_Z], [MUA_XR, MUA_YR, DECK + RT_H / 12]]   # east off the hood, north past the ERV, down into the top of the return trunk
assert roof_under_n(MUA_YR) - MUA_Z > (MUA_D / 2 + 2) / 12, "makeup air duct hits the north roof over the return trunk"
_mua_ft = sum(math.dist(a, b) for a, b in zip(MUA_PTS, MUA_PTS[1:]))
MUA_NOTE = ("Outdoor air for the range hood (owner, 11/21/2026). The ERV cannot do this job: it is balanced, pushing out as much as it brings in, so it gives nothing back "
            "for the 600 CFM the hood can blow out. Without it, in a house this tight the hood would mostly just pull the house under suction, move far less than its rating, "
            "and could pull air backward through the ERV and the plumbing vents. Ohio only requires makeup air with a fuel burning appliance inside (1503.6), and this house "
            "is all electric, so this is for performance, not code.")
ducts.append(dict(id="mua", name="Range hood makeup air duct", category="Ventilation", system="hvac.makeup_air", type="erv", shape="round", size=MUA_D, room="Attic",
    points=MUA_PTS, cfm=MUA_CFM,
    info=dict(model=f"{MUA_D} in round outdoor air duct, insulated, about {round(_mua_ft)} ft, into the main return trunk at the heat pump; damper and fan start with the hood",
        specs=[["Airflow", f"About {MUA_CFM} CFM with the hood on high, pushed by an inline fan so it matches the hood"],
               ["Duct", f"{MUA_D} in smooth galvanized, R-8 insulation with a vapor jacket all the way (the air in it is outdoor cold), about {round(_mua_ft)} ft, 2 elbows"],
               ["Outside", f"Shares the ERV's fresh air opening: one {SH_D} in hood on the west wall, {ftin_(SH_Z)} up, then a wye just inside, 8 in to the ERV and {MUA_D} in to this duct"],
               ["Into", "The top of the 34 x 14 main return trunk on the attic deck, just before the return plenum. It goes through the heat pump's filter and coil with the house air"],
               ["Damper", "Broan MD10TU, in the attic over the pantry; its pressure switch on the hood duct starts everything"],
               ["Fan", "10 in inline mixed flow fan on the east run, first in line after the wye"],
               ["Filter", "The heat pump's own 2 in MERV 13 filter rack. No separate cabinet (owner, 11/21/2026: filter everything that comes in; it still is)"]],
        notes=[MUA_NOTE,
               "Into the return, not the kitchen supply (owner, 12/3/2026). The blower moves the same air either way, so outdoor air entering the return just takes the place "
               "of part of the house air the blower would have pulled. It is filtered, mixed and, when the heat pump is running, heated or cooled before it reaches any room. "
               "The kitchen registers carry their normal airflow, so they are no louder with the hood on.",
               "Cold weather: the blower already runs whenever the ERV runs, so the outdoor air always mixes. With the blower at full flow (1,368 CFM) and 20 F outside the mix "
               "entering the heat pump is about 48 F with the hood on high and 59 F on medium. Fan only, that mix would come out of every register, so the heat pump must be "
               "heating while the hood runs in cold weather. Planned (owner, 12/3/2026): Home Assistant sees the damper open and, below about 40 F or above about 85 F outdoors, "
               "asks the thermostat for heating or cooling until the hood stops.",
               "The maker gives no minimum entering air temperature for this heat pump; its heating tables run from 50 to 80 F entering air. The mix stays at or above 50 F "
               "except with the hood on high below about 25 F outdoors. There the unit pulls more heat from the loop, so the thing to watch is the loop freeze sensor late in a hard winter.",
               "Why a fan still: the return's suction alone pulls some outdoor air in whenever the damper is open, but not a set amount. The fan, trimmed with its speed control, "
               "matches the hood on high. The motorized damper is shut whenever the hood is off. No backdraft damper: nothing on the return side pushes air backward.",
               "Summer: humid outdoor air now passes the cooling coil before it reaches a duct, so the kitchen supply duct no longer needs wrapping against sweating.",
               "Route: off the ERV's fresh air hood through a wye just inside the west wall (owner, 11/21/2026: no second hole), east along the clerestory wall with the fan and "
               "damper facing the open deck over the pantry, then north past the east side of the ERV, clear of its door, and down into the top of the return trunk. It stays above "
               "the attic deck the whole way, about 3 ft 10 in up, so it never passes through a floor truss and the heat pump's service access below it stays open. ASSUMED route and sizes."],
        placement="Attic: from the shared fresh air hood on the west wall by the pantry, east, then north past the ERV and down into the main return trunk at the heat pump.")))
MUA_DX = 4.9                                       # damper on the east run, just east of the ERV intake elbow (x 3.8), over open deck
MUA_FAN = [13.5, 20, MUA_D]                        # 10 in mixed flow inline fan, about 13-1/2 in body, 20 in long
MUA_FANX = 3.15                                    # on the east run, east of the wye and the ERV intake riser, before the damper
items += [
 dict(id="mua_intake", name="Fresh air intake hood (ERV and makeup air)", category="Ventilation", system="hvac.makeup_air", room="Exterior", layer="mechanical",
      builder="wall_cap", size=[17, 17, 9], at=[-0.07, MUA_Y0, round(SH_Z - 17 / 24, 3)], facing=270,
      info=dict(model=f"{SH_D} in intake wall hood with a 1/4 in screen, black (ASSUMED: a Seiho/Continental style louvred hood)",
        price=PRICE_PRIVATE,
        specs=[["Serves", f"Both the ERV's fresh air (8 in) and the range hood makeup air ({MUA_D} in), split by a {SH_D} x {MUA_D} x 8 in wye just inside the wall"],
               ["Height", f"Centre {ftin_(SH_Z)} up"], ["Screen", "1/4 to 1/2 in openings (Broan's instructions and code 303.6), no fine bug screen"],
               ["Airflow", f"About 80 CFM normally (ERV), about 680 CFM with the hood on high: about 870 ft per minute through the {SH_D} in collar"],
               ["Distances", f"About {MUA_Y0 - ERV_EX_Y:.1f} ft from the ERV exhaust hood and {HY - MUA_Y0:.1f} ft from the range hood cap (10 ft required)"]],
        notes=["One hole in the wall for both (owner, 11/21/2026). It replaces the ERV's own 8 in fresh air hood, so the wall still has just the two ERV hoods plus the range hood cap.",
               "Sized up to 12 in so the makeup air fan does not starve the ERV: with both running, the hood and screen cost about 0.06 in of extra suction at the wye, "
               "which may trim the ERV's fresh air a few CFM while the range hood runs hard. An 8 in shared hood would be far too small for 680 CFM (about 1,950 ft per minute, loud, and it would pull rain in).",
               "A louvred face with a generous drip edge keeps rain and snow out at the higher flow. No damper in the hood: the ERV runs all the time, and the makeup air duct has its own motorized damper.",
               "The laundry is a ventless combo, so there is no dryer vent to keep away from. The house's one plumbing vent comes out of this wall just north of the ERV exhaust hood, 14 ft from this hood (10 ft required; 12/28/2026).",
               "Swapped with the ERV exhaust hole on 11/22/2026 (owner) so the shared intake duct is shorter. It is now the south of the two ERV holes, by the pantry, "
               "about 4 ft north of the kitchen door and 5 ft above its head (intakes have no door clearance rule; exhausts need 3 ft)."],
        placement="West wall, high, over the pantry's attic: the ERV's fresh air hood, shared with the makeup air.")),
 dict(id="mua_fan", name="Makeup air fan", category="Ventilation", system="hvac.makeup_air", room="Attic", layer="ducts",
      builder="inline_fan", size=MUA_FAN, at=[MUA_FANX, MUA_YE, round(MUA_Z - MUA_FAN[0] / 24, 3)], facing=90,
      info=dict(model="10 in mixed flow inline duct fan, about 600 CFM at 0.4 in of pressure (ASSUMED class: Fantech FKD 10 XL, S&P TD-250 or similar)", price=PRICE_PRIVATE,
        specs=[["Airflow", "About 600 CFM against the hood, screen and duct, helped by the return's suction, so it matches the hood on high"],
               ["Runs", "Only while the hood runs on medium or high, started through a 24 V relay off the damper's transformer"],
               ["Power", "120 V from a junction box in the attic, the same one as the damper's transformer"],
               ["Where", "East run along the clerestory wall, about 3 ft off the west wall, before the damper; hung on rubber isolators"]],
        notes=["Since 12/3/2026 the makeup air goes into the return trunk, where the blower's suction helps. The fan stays so the amount is set by its speed control and not by whatever the return happens to pull.",
               "A speed control lets the installer trim it to match the hood on high during the blower door test, so the house ends up close to neutral."],
        placement="Attic over the pantry, on the makeup air duct just off the west wall.")),
 dict(id="mua_damper", name="Makeup air damper", category="Ventilation", system="hvac.makeup_air", room="Attic", layer="ducts",
      builder="zone_damper", size=[MUA_D, 12], at=[MUA_DX, MUA_YE, round(MUA_Z - (MUA_D / 2 + 0.15) / 12, 3)], facing=90,
      info=dict(model="Broan MD10TU 10 in universal automatic makeup air damper with pressure sensor kit", price=PRICE_PRIVATE,
        specs=[["Opens", "On its own when the hood runs: a pressure switch on the hood's duct senses the hood pushing air (0.05 in or more) and opens the damper; it closes when the hood stops"],
               ["Also starts", "The makeup air fan, through a 24 V relay wired across the damper (ASSUMED: Functional Devices RIB2401B or similar). No wire from the hood to the heat pump. The blower already runs with the ERV, so the makeup air mixes with the return air. Planned (owner, 12/3/2026): a spare contact on that relay tells Home Assistant the damper is open and, when it is cold or hot outdoors, it asks the thermostat for heating or cooling until the hood stops"],
               ["In the box", "Motorized damper, 24 V transformer, pressure switch, probe, 12 in of 1/4 in tubing, gasket, screws. No wall hood"],
               ["Wiring", "120 V to the transformer at the damper (a junction box in the attic), and a 2 wire low voltage cable from the pressure switch at the hood up to it"],
               ["Probe", "In the hood duct between the hood's own damper and the wall cap, as close to the hood as it goes; the switch within 6 ft of it, inside the hood box where it can be reached"],
               ["Install", "Flap vertical when closed, airflow arrow toward the heat pump, insulated with the duct, reachable for service"]],
        links=[["Broan MD10TU", "https://broan-nutone.com/en-us/accessory/md10tu"], ["AJ Madison listing", "https://www.ajmadison.com/cgi-bin/ajmadison/MD10TU.html"]],
        notes=["Picked because it works with any hood: no wire into the PM600SSV. Broan's guide says the switch may not trip on the lowest speeds. That is fine here: low speed is well "
               "under 400 CFM and the house's small leaks cover it, and it keeps the fan from running every time SmartSense idles the hood. If it should start on every "
               "speed, use a current sensing relay on the hood's power instead (for example Functional Devices RIBXGTA).",
               "Its set screw limits how far it opens; Broan says to set it with the hood on high. Test: hood on high, damper opens and the fan starts; hood off, both stop.",
               "Reach: from the attic deck over the pantry, about 3-1/2 ft up, east of the ERV."],
        placement="Attic over the pantry, on the makeup air duct just east of the ERV.")),
]

# ERV ducts. The unit is the top port model: all four 6 in ports on top (positions from the maker's submittal sheet), see ERV_P1 to ERV_P4.
# Outdoor side (Panasonic: 2 to 3 ft straight off each adapter, insulated ducts, separate hoods at least 10 ft apart).
# Swapped 11/22/2026 (owner: the shared intake was going to the far hole). The intake now leaves the east adapter, runs
# 2.6 ft straight south, then turns west to the shared fresh air hood by the pantry. The exhaust leaves the west adapter, turns
# west as soon as it leaves the unit, meets the wall and runs level north along it, at the ERV's own height, to a hood 10 ft
# 10 in north of the intake (owner, 11/18/2026: no climbing to the roof). It passes just over the geothermal risers and sits
# against the wall above the heat pump cabinet's height, so the floor of the service aisle stays open. Outdoor air in on the east
# adapter and fresh air out on the west one is the diagonal path a cross flow core gives; ASSUMED, check Broan's port drawing.
# If Broan's outdoor port is on the west side instead, the two 8 in ducts cross once just south of the unit (there is room).
OA_Y = MUA_Y0                                     # the shared fresh air hood
OA_X = 1.0                                        # centre of the run along the west wall
assert HY - OA_Y >= 10, "ERV intake within 10 ft of the range hood outlet (4101:8-15-01 1504.3)"
# Fresh air from outdoors: off the wye at the shared hood, a short way north along the wall, then 45 degrees across to the south west port.
ducts.append(dict(id="erv_wall_0", info_of="erv", type="erv", shape="round", size=8,
                  points=[[ERV_P4[0], ERV_P4[1], ERV_TOP], [ERV_P4[0], ERV_P4[1], SH_Z], [OA_X, ERV_P4[1] + (ERV_P4[0] - OA_X), SH_Z], [OA_X, OA_Y, SH_Z]]))
# Stale air to outdoors: up from the south east port, west over the intake port to the wall, north along the wall,
# down at 45 degrees once clear of the intake, then level under wall B's roof beam line (y about 22.4 to 22.9: the LVL that carries the north roof panel joint, its posts and the west wall
# pocket it bears in; [attic_beam] in config.toml, bottom about 15.2 ft until it is taped) to its hood about 1 ft north of that framing (owner, 12/11/2026).
ERV_HOOD_Z = DECK + 3.55                           # 13.6 ft: the duct top stays about 14 in under the beam
ducts.append(dict(id="erv_wall_1", info_of="erv", type="erv", shape="round", size=8,
                  points=[[ERV_P3[0], ERV_P3[1], ERV_TOP], [ERV_P3[0], ERV_P3[1], ERV_Z3], [OA_X, ERV_P3[1], ERV_Z3], [OA_X, ERV_P3[1] - 0.9, ERV_Z3],
                          [OA_X, ERV_P3[1] - 0.9 - (ERV_Z3 - ERV_HOOD_Z), ERV_HOOD_Z],
                          [OA_X, ERV_EX_Y, ERV_HOOD_Z], [-0.05, ERV_EX_Y, ERV_HOOD_Z]]))
# The stale air's own wall hood (owner, 12/22/2026: the run went through the wall with nothing on the outside).
items.append(dict(id="erv_exhaust_hood", name="ERV exhaust hood", category="Ventilation", system="hvac.exhaust", room="Exterior", layer="mechanical",
     builder="wall_cap", size=[12, 12, 6], at=[-0.07, ERV_EX_Y, round(ERV_HOOD_Z - 12 / 24, 3)], facing=270,
     info=dict(model="8 in exhaust wall hood with a 1/4 in screen, black, to match the fresh air hood (ASSUMED: louvred hood, same family as the intake)",
       price=PRICE_PRIVATE,
       specs=[["Serves", "The ERV's stale air: the bath and toilet room exhaust, about 80 to 100 CFM all the time"],
              ["Duct", "8 in round, level through about 6-1/2 in of SIP, the girts and the siding"],
              ["Height", f"Centre {ftin_(ERV_HOOD_Z)} up"],
              ["Distances", f"About {MUA_Y0 - ERV_EX_Y:.1f} ft north of the fresh air hood (10 ft required), well over 3 ft above any window"]],
       notes=["No damper in the hood: the ERV runs all the time (Broan's instructions use plain hoods with a screen). A gravity damper can be added if the owner wants one for when the ERV is off.",
              "About 1 ft north of wall B's roof beam framing (posts, jacks and header) so the hole misses it (owner, 12/11/2026). Seal the duct to the SIP skin and flash the hood like a window."],
       placement="West wall, high, over the west bedroom's attic: the ERV's stale air outlet, 12.5 ft north of the fresh air hood.")))
# Fresh air to building: up from the north east port, north over the heat pump beside the stale air main, onto the east half of the
# trunk top and into the trunk about 2-1/2 ft past the plenum (clear of the heater, see the ERV notes).
ducts.append(dict(id="erv_to_supply", info_of="erv", type="erv", shape="round", size=8,
                  points=[[ERV_P2[0], ERV_P2[1], ERV_TOP], [ERV_P2[0], ERV_P2[1], ERV_Z2], [ERV_P2[0], HP_N - 2.0, ERV_Z2], [ERV_XF, HP_N - 2.9, ERV_Z2], [ERV_XF, HP_N - 3.3, ERV_Z2],
                          [ERV_XF, HP_N - 3.3, ZTOP8], [ERV_XF, HP_N - 4.6, ZTOP8], [ERV_XF, HP_N - 4.6, ZTR + 8 / 12]]))

# ------------------------------------------------------------------ attic storage
# Black and yellow 27 gal hardware store totes on the attic deck, for a sense of scale (owner, 11/19/2026). One row along the
# north side of the open deck the ducts leave north of the laundry and hall, two high where the roof is low. The walkway is
# everything south of the row, the tallest part of the attic, so it is comfortable to walk through (owner, 11/19/2026: north row
# only for now, a second row may come later). Nothing sits on a duct or in the heat pump's service space.
TOTE = [20.1, 14.4, 30.4]                         # W x H x L in, lid on (HDX / Commander 27 gal tough tote, about 30 x 20 x 14 in)
TOTE_GAP = 4.0 / 12                               # between stacks, so each one can be pulled out
def roof_under(y): return CFG["roof"]["north_wall_height"] + y * CFG["roof"]["north_pitch"] / 12 - 0.9   # underside of the north roof SIP
def tote_row(x0, x1, y_back, facing, count):
    w = TOTE[0] / 12; n = int((x1 - x0 + TOTE_GAP) // (w + TOTE_GAP)); pitch = w + TOTE_GAP
    xs = [(x0 + x1) / 2 + (k - (n - 1) / 2) * pitch for k in range(n)]
    return [[round(x, 3), y_back, facing, count] for x in xs]
TOTE_N_BACK = 14.3                                # back edge: south of the trunk, the bed 1 return and the hall takeoffs (y 13.25)
STACKS = tote_row(5.8, 24.2, TOTE_N_BACK, 180, 2)   # east end clear of the server rack (12/23/2026)
TOTE_CX, TOTE_CY = 16.0, TOTE_N_BACK
for x, y, f, k in STACKS:                         # every stack clears the underside of the roof at its low (north) edge
    assert roof_under(y) - DECK - k * TOTE[1] / 12 > 1.5 / 12, (x, y, k)
# The attic's west end filled up to the living room side, over the spot the server rack left (owner, 12/22/2026: "the west side of
# the attic can kind of be filled with totes", blocking the way to the heat pump is fine with him): two more rows behind the first
# five stacks, three high where the roof allows it.
WEST = [[x, y, 180, k] for y, k in ((TOTE_N_BACK + 2.65, 2), (TOTE_N_BACK + 5.35, 3)) for x, *_ in STACKS[:5]]
for x, y, f, k in WEST:
    assert roof_under(y) - DECK - k * TOTE[1] / 12 > 1.5 / 12, (x, y, k)
ROW, STACKS = STACKS, STACKS + WEST
WEST_X1 = max(s[0] for s in WEST) + TOTE[0] / 24                               # the filled part's east edge
N_TOTES = sum(s[3] for s in STACKS)
WALK_N = TOTE_N_BACK + TOTE[2] / 12               # front of the row
WALK_S = CFG["ceilings"]["flat_rooms"][4][3]      # attic wall over the living room
CLR_N = min(roof_under(s[1]) - DECK - s[3] * TOTE[1] / 12 for s in ROW) * 12
def ftin(v): return f"{int(v)} ft {round((v - int(v)) * 12)} in"
items.append(dict(id="attic_totes", name="Storage totes", category="Storage", system="storage", room="Attic", layer="storage",
    builder="tote_stacks", size=TOTE, at=[TOTE_CX, TOTE_CY, DECK], facing=180,
    stacks=[[round(x - TOTE_CX, 3), round(y - TOTE_CY, 3), f, k] for x, y, f, k in STACKS],
    info=dict(model=f"{N_TOTES} black and yellow 27 gal tough totes, for scale", price=PRICE_PRIVATE,
        specs=[["Tote", "About 30 x 20 x 14-1/2 in with the lid on, 27 gal"],
               ["Row", f"{len(ROW)} stacks along the north side, 2 high, clearing the roof by about {CLR_N:.0f} in at the back"],
               ["West end", f"{len(WEST)} more stacks in two rows, 2 and 3 high, filling the attic from the living room side to the first row"],
               ["Walkway", f"East of the filled part, about {ftin(WALK_S - WALK_N)} wide south of the row, {ftin(roof_under(WALK_N) - DECK)} of headroom at the totes rising to {ftin(roof_under(WALK_S) - DECK)} at the south wall"],
               ["Spacing", "4 in between stacks so any one can be pulled out"]],
        notes=["Shows how much fits along the north side of the open deck north of the laundry that the ducts leave free (owner, 11/19/2026). Not packed tight. "
               "The row is held to 2 high because the roof comes down to about 2-1/2 ft over the deck there.",
               "The west end is filled, over the spot the server rack left (owner, 12/22/2026). It closes the walkway to the heat pump, which the owner accepts: "
               "to service the heat pump, ERV or condensate pump, the stacks along the south side have to come out first. Codes ask for a clear path to attic "
               "equipment (IRC M1305), so expect to leave this part empty for inspections. ASSUMED layout.",
               "Weight: a full tote of household things is roughly 30 to 50 lb. The deck is on 24 in open web trusses; ask the truss maker for the attic storage load they were designed for: the filled west end comes to roughly 20 lb per square foot at 40 lb a tote."],
        placement="On the attic deck, along the supply trunk on the north side and filling the west end.")))

# ------------------------------------------------------------------ server rack (owner, 12/23/2026: over the bedroom hall by the study)
# A 15U four post open frame rack on casters, on the deck the living room ducts gave up when their runs were shortened, facing south to
# the walkway. The roof sets how far north it can stand: its back is just south of the hall's south wall, the first place 15U fits under
# the slope. The owner's rack is adjustable and he may put two side by side. It stood at the west end of the walkway from 11/20 and
# in the northeast corner from 12/22/2026.
RACK = [23.6, 32.5, 26.0]                         # W x H x D in: 15U of rails, 26-1/4 in, plus the frame and 3 in casters
RACK_PAD = [26.0, 0.75, 27.0]                     # 3/4 in plywood pad under it, W x T x D in
RACK_X, RACK_YB = 25.5, 15.9                      # centre, back edge
RACK_YF = RACK_YB + RACK[2] / 12
RACK_HOLE = [round((bay(25.32) - RACK_X) * 12, 2), 17.0]   # its cable hole through the deck, in from the centre and the back edge: under the rack, in the middle of a truss bay with no duct in it
_rack_top = RACK_PAD[1] + RACK[1]
RACK_HEAD = min(roof_under(RACK_YB), roof_under(RACK_YF)) - DECK - _rack_top / 12      # clearance over the top at its low edge
assert RACK_HEAD > 4 / 12, RACK_HEAD
items.append(dict(id="server_rack", name="Server rack", category="Network", system="lowvolt.network", room="Attic", layer="mechanical",
    builder="server_rack", size=RACK, pad=RACK_PAD, at=[RACK_X, RACK_YB, DECK], facing=180, units=15, hole=RACK_HOLE,
    gear=[[15, 1, "patch", "24 port Cat 6 patch panel"], [14, 1, "switch", "24 port network switch"], [13, 1, "router", "Router or firewall"],
          [11, 4, "nas", "4U storage server"], [2, 2, "ups", "2U UPS"]],
    info=dict(model="15U four post open frame rack on casters, 19 in rails, about 24 W x 26 D x 32-1/2 H in (ASSUMED, the owner's own rack is adjustable)",
        price=PRICE_PRIVATE,
        specs=[["Size", "15U, 26 in deep. The final size is still open"],
               ["What fits", f"Up to about {(roof_under(RACK_YB) - DECK) * 12 - 4:.0f} in tall in all where it stands. A taller one has to stand further south"],
               ["Headroom", f"About {RACK_HEAD * 12:.0f} in over the top at its low (north) edge, {(roof_under(RACK_YF) - DECK) * 12 - _rack_top:.0f} in at the front"],
               ["Service", f"About {ftin(WALK_S - RACK_YF)} clear in front, to the wall over the living room, and about {(RACK_YB - 12.75) * 12:.0f} in behind it, low, to the supply trunk"],
               ["Power", "Its own 20 A circuit (A1) to an outlet with four plugs, through a 2U UPS"],
               ["Cables", "Home runs drop through the deck under it and run along the truss space"],
               ["Gear shown", "Example only, for scale: patch panel, switch, router, server, desktop, UPS"]],
        notes=["Moved here from the attic's northeast corner (owner, 12/23/2026: over the hall by the study), onto deck freed by shortening the living room ducts.",
               f"You kneel at it: the attic is about {ftin(roof_under(RACK_YB) - DECK)} high at its back and {ftin(roof_under(RACK_YF) - DECK)} at its front.",
               "Two side by side: a second one needs about 26 in more. It fits to the west if the last stack of totes in the row comes out.",
               "Heat: a small home rack gives off roughly 200 to 600 W all the time, more with the desktop in it. "
               "The owner is fine with the attic's temperature swinging near the rack (11/29/2026), so no return grille is planned.",
               "Noise: it stands over the north end of the laundry, not over a bedroom.",
               "Weight: a loaded 15U rack can reach 200 to 350 lb. The plywood pad spreads it over two trusses, just south of the hall's south wall; ask the truss maker what they take.",
               "For Home Assistant later: a UPS with a network card or USB reports power and runtime, and a temperature sensor on the rack shows how warm the attic gets."],
        placement="Attic, by the bedroom hall and the study: just south of the hall's south wall, over the north end of the laundry, facing the walkway.")))
# ------------------------------------------------------------------ heat pump condensate to the washer drain (owner, 12/3 and 12/6/2026)
# The owner wants the condensate in the laundry's washer drain. It cannot fall there by gravity: under the unit the truss space
# is full of the south supply main and the bedroom return, and on the deck the return plenum and the main return
# are in the way. So a mini condensate pump sits on the deck beside the EZ-Trap at the unit's drain end, and a 3/8 in tube
# runs to a recessed washer outlet box behind the combo washer dryer. Nothing hangs in mid air (owner, 12/22/2026): the tube
# crosses the narrow aisle on the deck, follows the foot of the west wall north past the ERV exhaust duct, goes up the wall,
# along the ceiling (the roof panels' inside face) into the corner over the laundry's south wall, east in that corner,
# and down inside that wall (it is one 2x6 wall from the slab up through the attic, its bays open on the attic side).
CP_AT = [round(HP_X - 21.7 / 12 - 0.52, 3), 24.05, DECK]        # back against the pad's west edge, south of the trap
CD = 0.5                                           # 3/8 in tube, in (drawn a little fat so it reads)
CT_X = HP_X - 21.7 / 12 - 0.5                      # the drain stub's end, 6 in west of the cabinet
CT_Z = HP_Z + 1.5 / 12
CL_R = (CD / 2 + 0.05) / 12                        # tube centre off the surface it is clipped to
def ceil_z(y): return CFG["roof"]["north_wall_height"] + y * CFG["roof"]["north_pitch"] / 12 - CL_R * 1.05   # tube centre against the roof panels' inside face
CL_XW = 0.5 + CL_R                                 # on the west wall's bare inside face
CL_YN = 20.45                                      # up the wall just north of the ERV exhaust duct (y 21.185, 8 in plus insulation), which hugs the wall south of there
WB_X = 24.65                                       # washer box: the east side of the stud bay (x 23.794 to 25.003) the drain stub comes up in
WR_X = 23.95                                       # the washer's drain and vent riser: the west side of the same bay
CD_X = 24.46                                       # the condensate tube through the floor: between the living 1 duct and the next truss
WB_Y = built_face(22.408, "y", WB_X)               # laundry face of the wall
WB_Z = 42 / 12                                     # box centre
WB_WALL = WB_Y + 2.75 / 12                         # middle of the 2x6 wall
CL_YC = WB_Y - CL_R - 0.04                         # in the corner of the ceiling and the laundry's south wall
CL_XS = 23.794 + 0.07                              # beside the stud just west of the washer box, on standoff clips (closer, make_house.py leaves that stud out)
CP_OUT = [round(CP_AT[0] - 2 / 12, 3), round(CP_AT[1] + 1.5 / 12, 3), round(DECK + 4.7 / 12, 3)]     # the pump's outlet, on top
CL_PTS = [[round(v, 3) for v in p] for p in (
    CP_OUT, [CP_OUT[0], CP_OUT[1], CP_OUT[2] + 0.08], [CP_AT[0] - 0.4, CP_OUT[1], CP_OUT[2] + 0.08], [CP_AT[0] - 0.4, CP_OUT[1], DECK + CL_R],   # over the pump's edge, down to the deck
    [CL_XW, CP_OUT[1], DECK + CL_R], [CL_XW, CL_YN, DECK + CL_R], [CL_XW, CL_YN, ceil_z(CL_YN)],                    # across the aisle, north along the wall, up it
    [CL_XW, CL_YC, ceil_z(CL_YC)], [CL_XS, CL_YC, ceil_z(CL_YC)],                                                   # up the ceiling's slope, then east in the corner
    [CL_XS, CL_YC, ceil_z(CL_YC) - 0.2], [CL_XS, WB_WALL, ceil_z(CL_YC) - 0.3],                                     # under the top plate into the open bay
    [CL_XS, WB_WALL, DECK + 1.0], [CD_X, WB_WALL, DECK + 0.5])]                                                     # down the stud, over to the box's line
CL_LEN = round(sum(math.dist(a, b) for a, b in zip(CL_PTS, CL_PTS[1:])) + DECK + 0.5 - WB_Z - 3 / 12)
items += [
 dict(id="condensate_pump", name="Condensate pump", category="HVAC", system="hvac.air", room="Attic", layer="mechanical",
      builder="condensate_pump", size=[6, 4, 4], at=CP_AT, facing=270,
      info=dict(model="Mini condensate pump with a separate reservoir and a safety switch, for example Sauermann Si-30 (ASSUMED, not picked)",
        specs=[["Lift", "About 6 ft up from the deck to the ceiling, then all level or down: well inside a mini pump's 33 ft of head"],
               ["Flow", "The GZT048 makes about 1 to 2 pints an hour on a muggy day; a mini pump moves 3 or more gallons an hour"],
               ["Power", "120 V, needs an outlet on the deck near the unit (not drawn yet)"],
               ["Safety", "High water switch wired to the heat pump's thermostat circuit, so the unit stops cooling if the pump fails"],
               ["Tube", f"3/8 in vinyl or PE tube, about {CL_LEN} ft"],
               ["Siphon", "The tube ends about 6 ft below the pump, so fit the pump maker's anti siphon fitting at the high point"]],
        notes=["Why a pump: the owner asked for the condensate to go to the washer drain in the laundry (12/3/2026), and no gravity route reaches it. "
               "The truss space under the unit holds the 12 x 10 south supply main and the 10 in bedroom return, and on the deck the return plenum and the main return block a sloped line.",
               "The unit sits on a 6-1/2 in pad for the EZ-Trap. A mini pump's reservoir is only about 2 in tall, so the trap's outlet still falls into it; a tank style pump's inlet would be too high.",
               "No pump option: the utility room floor drain is right below the unit, so a 3/4 in line straight down the wall would drain by gravity.",
               "Over a finished ceiling a secondary drain pan under the unit, with its own float switch, is still the usual code answer."],
        placement="On the deck against the unit's pad, at the drain (north) end on the west side, beside the EZ-Trap. It stands about 4 in tall, under the bottom of the blower door.")),
 dict(id="washer_box", name="Washer outlet box", category="Plumbing fixture", system="plumbing.laundry", room="Laundry", layer="mechanical",
      builder="washer_box", size=[8, 10, 3.5], at=[WB_X, round(WB_Y - 0.01, 4), WB_Z - 5 / 12], facing=0,
      info=dict(model="Recessed washing machine outlet box with quarter turn valves and a 2 in drain, for example Oatey Quadtro (ASSUMED)",
        specs=[["Height", "Centre about 42 in up, above the washer's 36-1/4 in valves and hidden behind the 46-7/10 in tall unit"],
               ["Drain", "2 in standpipe and trap in the wall to the building drain under the slab"],
               ["Condensate", "The heat pump's 3/8 in tube ends over the standpipe opening with an air gap"]],
        notes=["In the same stud bay as the drain stub in the slab, so no stud is cut for the drain (moved with the washer, 12/28/2026).",
               "Hot and cold come up in the same stud bay from the slab, like the laundry sink supplies (ASSUMED route)."],
        placement="Laundry south wall behind the washer dryer, in the stud bay its drain comes up in.")),
]
runs.append(dict(id="hp_cond_trap", name="Condensate trap", category="HVAC", system="hvac.air", dia=1.05, mat="condensate",
    points=[[round(CT_X, 3), HP_Y - 28 / 12 + 0.5, round(CT_Z, 3)], [round(CT_X - 0.1, 3), HP_Y - 28 / 12 + 0.5, round(CT_Z, 3)],
            [round(CT_X - 0.1, 3), HP_Y - 28 / 12 + 0.5, round(DECK + 1.6 / 12, 3)], [round(CT_X - 0.1, 3), 23.62, round(DECK + 1.6 / 12, 3)],
            [round(CT_X - 0.1, 3), 23.62, round(CT_Z - 1.5 / 12, 3)], [round(CT_X - 0.1, 3), 23.92, round(CT_Z - 1.5 / 12, 3)],
            [round(CP_AT[0] - 2 / 12, 3), 23.92, round(CT_Z - 1.5 / 12, 3)], [round(CP_AT[0] - 2 / 12, 3), 23.92, round(DECK + 2.6 / 12, 3)]],
    info=dict(model="EZ-Trap (with the unit) in 3/4 in PVC",
        specs=[["Height", "6-1/2 in from the drain stub down to the bottom of the trap, so the unit sits on a 6-1/2 in pad"]],
        notes=["The unit is tilted 1/4 to 1/2 in toward this end (GZT manual p.19, p.35). The trap's outlet spills into the pump's reservoir."])))
runs.append(dict(id="hp_cond_line", name="Condensate line", category="HVAC", system="hvac.air", dia=CD, mat="condensate", points=CL_PTS,
    info=dict(model="3/8 in condensate tube from the pump to the washer box",
        specs=[["Route", "Across the aisle on the deck, along the foot of the west wall, up the wall north of the ERV exhaust duct, along the ceiling to the corner over the "
                         "laundry's south wall, east in that corner, then down inside the wall to the washer box"],
               ["Length", f"About {CL_LEN} ft"], ["Fixing", "Clipped to the wall, ceiling and stud every 2 ft or so. Cover the foot or so across the aisle with a low cord ramp"],
               ["Ends", "Over the washer standpipe with an air gap, so the drain can never back up into the tube"]],
        notes=["Owner, 12/22/2026: along the ceiling, over to the laundry, then down, instead of hanging in mid air. The pump pushes it, so the line needs no slope.",
               "The ERV exhaust duct hugs the west wall beside the unit, so the tube goes up just north of where that duct turns out through the wall.",
               "The attic sits inside the insulated roof, so the tube should not freeze."])))
runs.append(dict(id="hp_cond_drop", info_of="hp_cond_line", dia=CD, mat="condensate", in_wall=True,
    points=[[CD_X, round(WB_WALL, 3), DECK + 0.5], [CD_X, round(WB_WALL, 3), 4.4], [WB_X, round(WB_WALL, 3), 4.2], [WB_X, round(WB_WALL, 3), round(WB_Z + 3 / 12, 3)]]))
runs.append(dict(id="washer_drain", name="Washer drain", category="Laundry sink plumbing", system="plumbing.laundry", dia=2.375, mat="pvc", in_wall=True,
    points=[[WB_X, round(WB_WALL, 3), round(WB_Z - 4 / 12, 3)], [WB_X, round(WB_WALL, 3), 1.27], [WB_X - 0.33, round(WB_WALL, 3), 1.27],
            [WB_X - 0.33, round(WB_WALL, 3), 1.5], [WR_X, round(WB_WALL, 3), 1.49]],                # standpipe, trap, trap arm into the riser
    info=dict(model="2 in PVC standpipe and trap", specs=[], notes=["From the washer box down to a trap in the wall, then into the riser on the drain stub, which carries on up as the vent (see Laundry vent). Exact fittings and heights are the plumber's call."])))
_wv, _wy = round(WB_Z - 5 / 12, 3), round(WB_WALL + 2.4 / 12, 3)      # valve inlets; the cold goes up behind the standpipe; hot is on your left as you face the box
for k, (nm, m, pts) in enumerate((("cold", "pex_cold", [[24.94, _wy, 0.0], [24.94, _wy, 2.85], [round(WB_X - 2.5 / 12, 3), _wy, 2.85], [round(WB_X - 2.5 / 12, 3), _wy, _wv]]),
                                  ("hot", "pex_hot", [[round(WB_X + 2.5 / 12, 3), round(WB_WALL + 1 / 12, 3), 0.0], [round(WB_X + 2.5 / 12, 3), round(WB_WALL + 1 / 12, 3), _wv]]))):
    r = dict(id=f"washer_{nm}", dia=0.625, mat=m, in_wall=True, system="plumbing.laundry", category="Laundry sink plumbing", points=pts)
    if nm == "hot": r.update(name="Washer supplies", info=dict(model="1/2 in PEX, hot and cold", specs=[], notes=["Up from the slab in the same stud bay to the box's valves (ASSUMED route)."]))
    else: r["info_of"] = "washer_hot"
    runs.append(r)
# ------------------------------------------------------------------ plumbing vents (owner, 12/28/2026)
# The owner: model the plumbing ventilation, coming out with the HVAC exhaust. Every bath and the laundry vent up their own wall
# into the attic, join one 3 in pipe there and leave at the west wall just above the ERV exhaust hood, as their own pipe
# (never into a duct). The owner, 1/1/2027: the main belongs along the attic's high line, on the living room's north wall. It hugs the
# roof there, beside wall B's LVL beam west of the hall (S-12: 11 7/8 in deep, tight under the roof), and never hangs below it. Staying
# that high, and rising all the way out, it goes through the roof edge board (rake fascia), not under the overhang. Risers stand on the drain stubs as built, read off the overhead drone photo of the bare slab (DJI_0143,
# 10/10/2026, squared up on the four slab corners, good to about 3 in) and checked against the drains in the gravel (DJI_0958, 9/16/2026).
# Rules: Ohio Plumbing Code (2021 IPC) 903.1.4 wall terminals (10 ft over grade, no soffit vents over it), 903.5 (10 ft from an
# air intake or window, or 3 ft above it), 905.2 (drains back by gravity).
VT_Y = 22.2                                        # the 3 in main's line: against wall B's studs on the attic side, north of the beam
VT_D, VB_D = 3.5, 2.375                            # 3 in and 2 in PVC, outside
VT_XE = 30.65                                      # east end: the stud bay the master bath's vent comes up in
VT_OUT = 15.6                                      # centre where it leaves the house, in the middle of the rake fascia
VT_XF = -1.1                                       # the rake fascia's outside face
VT_BEAM = 9.0 + 22.49 * CFG["roof"]["north_pitch"] / 12 - 11.875 / 12        # bottom of wall B's beam, if its top is tight under the roof panels (height not measured)
WALL_B = 22.637                                    # middle of the 2x6 wall between the laundry and the living room
def vt_z(x): return 15.58 - x / 96                 # centre: 1/8 in per ft, down to the east
def vrun(id, points, name=None, dia=VB_D, model=None, specs=(), notes=(), info_of=None, in_wall=False):
    r = dict(id=id, category="Plumbing vents", system="plumbing.vent", dia=dia, mat="pvc", points=[[round(v, 3) for v in p] for p in points])
    if in_wall: r["in_wall"] = True
    if info_of: r["info_of"] = info_of
    else: r.update(name=name, info=dict(model=model, specs=[list(q) for q in specs], notes=list(notes)))
    runs.append(r)
_rin = lambda y: CFG["roof"]["north_wall_height"] + y * CFG["roof"]["north_pitch"] / 12        # the roof panels' inside face
assert _rin(VT_Y) - vt_z(0) > VT_D / 24 + 0.05, "the vent main hits the roof"
assert vt_z(11.9) - VT_D / 24 > VT_BEAM, "the vent main hangs below the beam over the way to the heat pump"
assert _rin(VT_Y) - 0.94 + 3.5 / 12 < VT_OUT < _rin(VT_Y) + 0.09 - 3.5 / 12, "the vent's flange is not inside the rake fascia's 12 in face"
VT_CLEAR = MUA_Y0 - 17 / 24 - VT_Y - VT_D / 24     # pipe edge to the fresh air hood's edge
assert VT_CLEAR > 10, "plumbing vent within 10 ft of the fresh air hood"
VT_STUB = "Drone photo of the bare slab, 10/10/2026, good to about 3 in"
vrun("vent_main", [[VT_XE, VT_Y, vt_z(VT_XE)], [0.0, VT_Y, vt_z(0)], [VT_XF - 0.02, VT_Y, VT_OUT]], "Plumbing vent main", VT_D,
     "3 in PVC, one pipe for the whole house",
     [["Serves", "Master bath, hall bath, guest bath and laundry"], ["Way out", f"Through the west roof edge board, {ftin_(VT_OUT)} up, {12 * (VT_Y - ERV_EX_Y):.0f} in south of the ERV exhaust hood and {VT_OUT - ERV_HOOD_Z:.0f} ft above it"],
      ["Slope", "About 1/8 in per ft or more, rising to the west wall, so damp drains back to the drains"],
      ["Fresh air hood", f"{VT_CLEAR:.1f} ft away edge to edge (10 ft required)"]],
     ["Owner, 12/28/2026: bring the plumbing vents out with the HVAC exhaust. It is a separate pipe beside it: a plumbing vent may never join a duct.",
      "3 in so frost cannot close the end in a cold snap, and because the run is long.",
      "Along the attic's high line on the living room's north wall, close under the roof (owner, 1/1/2027). West of the hall it runs beside the LVL beam and stays above the beam's bottom, so it takes no headroom on the way to the heat pump.",
      "The kitchen sink is the one drain not on it (see Kitchen sink vent).",
      "It goes out through the roof edge board because it must keep rising to the outlet: under the board it would have to hang about 9 in lower, below the beam. About 1 ft of it crosses the open overhang between the wall and the board. That also keeps the outlet out from under the overhang.",
      "Layout for the plumber to confirm: sizes, supports and the outlet through the edge board, which wants a sealed flange."])
MED_M = [i_ for i_ in CFG["furnishings"]["items"] if i_.get("type") == "medicine_cabinet" and i_.get("vanity") == "vanity1" and not i_.get("removed")]
VM_REC = any(i_.get("mount") != "surface" for i_ in MED_M)      # recessed cabinets in the way (owner 12/31/2026): jog over between them below the outlets
VM_J = 26.1 if len(MED_M) > 1 else 28.42             # a single wide one: round its south side, in the stud bay past its header
VM_Z = 2.45 if len(MED_M) > 1 else 2.0
vrun("vent_master", ([[31.3, 26.63, 0], [31.3, 26.63, VM_Z], [31.3, VM_J, round(VM_Z + abs(VM_J - 26.63), 3)], [31.4, VM_J, 8.3], [31.4, WALL_B, 8.4]] if VM_REC else
                     [[31.3, 26.63, 0], [31.3, 26.63, 8.3], [31.3, WALL_B, 8.4]]) + [[VT_XE, WALL_B, 8.42], [VT_XE, WALL_B, 9.15]], "Master bath vent",
     model="2 in PVC", in_wall=True,
     specs=[["Serves", "Both sinks, the toilet and the shower, through the sink drain"], ["Stub", VT_STUB],
            ["Route", "Up the wall behind the vanity, " + (("over to the gap between the medicine cabinets, up, " if len(MED_M) > 1 else "round the south side of the medicine cabinet, up, ") if VM_REC else "") + "north inside the wall above door height, into the laundry's south wall, then straight up that wall to the main"]],
     notes=["It cannot go straight up: a floor truss sits right on top of the vanity wall.", "The level part passes through studs near the top of the 2x6 wall: a 2 3/8 in pipe is 43 percent of the stud. Fine in a wall that carries no load; the framer should confirm or add stud shoes.",
            "ASSUMED: the toilet and shower are vented by the sink's pipe, as the drains in the gravel photo suggest. The plumber confirms."])
vrun("vent_master_up", [[VT_XE, WALL_B, 9.15], [VT_XE, WALL_B, vt_z(VT_XE) - 0.1], [VT_XE, VT_Y, vt_z(VT_XE)]], info_of="vent_master", in_wall=True)
VL_X = 22.656                                      # the laundry's stud and truss bay
vrun("vent_laundry", [[21.97, WALL_B, 0], [21.97, WALL_B, 8.35], [VL_X, WALL_B, 8.37], [VL_X, WALL_B, 9.15]], "Laundry vent", model="2 in PVC", in_wall=True,
     specs=[["Serves", "The laundry sink and the washer"], ["Stubs", VT_STUB],
            ["Route", "Both risers go up the laundry's south wall, join over head height, then straight up the same wall to the main"]],
     notes=["The laundry sink's air admittance valve is gone: with a real vent in the wall it is not needed.",
            "The washer stands at its own drain stub (moved 12/28/2026). Its riser leans to the west side of the stud bay to leave room for the washer box."])
vrun("vent_washer", [[WASHER_STUB, WALL_B, 0], [WASHER_STUB, WALL_B, 0.3], [WR_X, WALL_B, 0.81], [WR_X, WALL_B, 8.33], [VL_X, WALL_B, 8.37]], info_of="vent_laundry", in_wall=True)
vrun("vent_laundry_up", [[VL_X, WALL_B, 9.15], [VL_X, WALL_B, vt_z(VL_X) - 0.1], [VL_X, VT_Y, vt_z(VL_X)]], info_of="vent_laundry", in_wall=True)
VH_X = 22.81                                       # middle of the 2x6 wall between the hall bath and the study
vrun("vent_hall", [[VH_X, 8.9, 0], [VH_X, 8.9, 9.4], [VH_X, 10.6, 9.42]], "Hall bath vent", model="2 in PVC", in_wall=True,
     specs=[["Serves", "The sink, toilet and tub, through the sink drain"], ["Stub", VT_STUB],
            ["Route", "Up the wall behind the vanity, south inside it just over the top plates, then along one truss bay under the attic floor to the laundry's vent in the living room's north wall"]],
     notes=["ASSUMED: the toilet and tub are vented by the sink's pipe. The tub and toilet drains were not laid yet in the gravel photo, so ask the plumber."])
vrun("vent_hall_up", [[VH_X, 10.6, 9.42], [VL_X, 11.1, 9.43], [VL_X, WALL_B, 9.57]], info_of="vent_hall")      # over the cables that cross the bay, and under the deck: nothing hangs over the walkway
VP_X, VP_Y = 5.6, 29.85
VP_YS, VP_Y = VP_Y, 29.38                          # stub; round the north side of the medicine cabinet (owner 12/31/2026), then back in line to miss the supply duct
vrun("vent_guest", [[VP_X, VP_YS, 0], [VP_X, VP_YS, 2.9], [VP_X, VP_Y, 2.9 + VP_YS - VP_Y], [VP_X, VP_Y, 7.05], [VP_X, VP_YS, 7.05 + VP_YS - VP_Y], [VP_X, VP_YS, 9.15]], "Guest bath vent", model="2 in PVC", in_wall=True,
     specs=[["Serves", "The guest bath sink and toilet, through the sink drain"], ["Stub", VT_STUB],
            ["Route", "Up the wall behind the vanity, about 6 in north to pass the medicine cabinet and back over it, on up into the attic, then north beside the heat pump, over the litter box exhaust and under the beam, and up into the main"]],
     notes=["The stub is on the west wall behind the vanity, so the sink rough in already matches the vanity as drawn.",
            "The utility room floor drain is on the same branch about 3 ft away; how its trap is vented is the plumber's call."])
VP_Z = 14.9                                        # under the beam, over the litter box exhaust
vrun("vent_guest_up", [[VP_X, VP_YS, 9.15], [VP_X, VP_YS, 14.35], [VP_X, VT_Y, VP_Z], [VP_X, VT_Y, vt_z(VP_X)]], info_of="vent_guest")
vrun("vent_kitchen", [[9.41, 51.33, 0], [9.41, 51.33, 1.75]], "Kitchen sink vent", model="Air admittance valve on the 2 in drain riser",
     specs=[["Where", "Inside the sink base, at the back"], ["Stub", VT_STUB]],
     notes=["The kitchen sink is on the south wall under a sloped ceiling with solid panels all round, so there is no wall or attic to take a pipe up to the main. An air admittance valve lets air in under the sink and never lets it out.",
            "Ohio's plumbing code allows one where the house also has a real vent to outdoors, which the main is. It must stay reachable. The other choice is a second pipe through the low roof. The plumber and inspector confirm."])
# Under the kitchen sink (owner 1/1/2027: the cabinet is open inside now). The disposal's elbow points west; its trap drops beside it
# and the arm runs back to the riser, 4 in and more under the valve. Water: a hot and a cold line up through the floor to the faucet.
for id_, nm_, d_, m_, p_, mo_, no_ in (
        ("ksink_trap", "Kitchen sink drain", 1.9, "pvc", [[9.158, 50.455, 1.75], [9.158, 50.455, 1.12], [9.158, 50.59, 1.02], [9.158, 50.74, 1.12], [9.158, 50.74, 1.34], [9.158, 51.2, 1.325], [9.29, 51.33, 1.32], [9.41, 51.33, 1.315]],
         "1 1/2 in PVC P trap and trap arm", "From the disposal through a P trap to the 2 in riser at the back of the cabinet. The dishwasher and the water filter drain into this line too (hoses not drawn). ASSUMED layout, the plumber decides."),
        ("ksink_hot", "Kitchen sink supplies", 0.625, "pex_hot", [[10.35, 51.33, 0], [10.35, 51.33, 1.9], [9.84, 51.26, 2.5], [9.84, 51.26, 2.9]],
         "1/2 in PEX, hot (red) and cold (blue)", "Up through the cabinet floor to the faucet, hot on the left as you face the sink. ASSUMED positions: where the lines come up has not been measured."),
        ("ksink_cold", None, 0.625, "pex_cold", [[10.13, 51.33, 0], [10.13, 51.33, 1.9], [9.76, 51.26, 2.35], [9.76, 51.26, 2.9]], None, None)):
    dhw(id_, nm_, d_, m_, p_, mo_, [no_] if no_ else None, info_of=None if nm_ else "ksink_hot", system="plumbing.kitchen", category="Kitchen sink plumbing")
items.append(dict(id="kitchen_aav", name="Kitchen sink air admittance valve", category="Plumbing vents", system="plumbing.vent", room="Kitchen", layer="mechanical",
     builder="aav", size=[3.1, 4, 3.1], at=[9.41, 51.33, 1.75], facing=0,
     info=dict(model="2 in air admittance valve, for example Studor or Oatey Sure-Vent (ASSUMED)", specs=[["Height", "At least 4 in above the sink's trap arm"]],
       notes=["Lets air in when the sink drains and shuts by gravity, so no sewer gas comes out."], placement="On the sink's drain riser at the back of the sink base.")))
items.append(dict(id="vent_terminal", name="Plumbing vent outlet", category="Plumbing vents", system="plumbing.vent", room="Exterior", layer="mechanical",
     builder="vent_terminal", size=[7, 7, 4], at=[VT_XF, VT_Y, round(VT_OUT - 3.5 / 12, 3)], facing=270,
     info=dict(model="3 in pipe end with a black flange and a bird and rodent screen (ASSUMED)",
       specs=[["Height", f"Centre {ftin_(VT_OUT)} up"], ["Below it", f"The ERV exhaust hood, {VT_OUT - ERV_HOOD_Z:.0f} ft down and {12 * (VT_Y - ERV_EX_Y):.0f} in north"],
              ["Fresh air hood", f"{VT_CLEAR:.1f} ft south, edge to edge (10 ft required)"], ["Windows", "About 7 ft 6 in above the west bedroom's windows (3 ft required)"]],
       notes=["Owner, 12/28/2026: out with the HVAC exhaust; 1/1/2027: the main along the attic's high line, which brings it out through the roof edge board. Seal the pipe to the SIP skin and to the board.", "On still cold days damp air from the pipe can leave a mark on the board around it, so let the end stand a few inches proud."],
       placement="West roof edge board, just above the ERV exhaust hood.")))
# ------------------------------------------------------------------ breaker panel (owner on site 11/30/2026)
# Four 1 in conduits come up through the slab in the hall 2 south wall (wall C, 2x6), in the second stud bay west of the
# master bedroom to closet pocket door's west edge (x 31.54); the panel goes above them. A-11 also labels the electrical
# panel at the laundry's east end. Panel faces the laundry. Size and height ASSUMED.
PNL_X, PNL_W, PNL_H, PNL_TOP = 29.6, 14.25, 35.5, 72.0
PNL_FACE = built_face(15.491, "y", PNL_X)
items.append(dict(id="breaker_panel", name="Breaker panel", category="Electrical", system="electrical", room="Laundry", layer="electrical",
    builder="breaker_panel", size=[PNL_W, PNL_H, 0.9], at=[PNL_X, round(PNL_FACE, 4), round((PNL_TOP - PNL_H) / 12, 4)], facing=180,
    info=dict(model="200 A main breaker load centre, flush in the wall (ASSUMED until the electrician picks it)",
        specs=[["Where", "Laundry side of the hall 2 south wall, in the second stud bay west of the master bedroom closet pocket door (owner 11/30/2026)"],
               ["Size", f"{PNL_W:g} W x {PNL_H:g} H in, about 3 3/4 in deep in the 2x6 bay (ASSUMED)"],
               ["Height", f"top at {PNL_TOP:g} in, under the 6 ft 7 in top breaker limit (ASSUMED)"],
               ["Conduits", "Four 1 in conduits up through the slab under it: to the wall oven, the cooktop, the island and under the kitchen sink"]],
        notes=["The owner 11/30/2026: the conduits are already in the slab. The owner 12/10/2026: they go to the island, under the oven, under the cooktop and under the kitchen sink. "
               "Where each one comes up is ASSUMED until it is found on site; they are drawn as straight runs under the slab.",
               "A-11 labels the electrical panel at the laundry's east end and shows a meter and disconnect."])))
# The four come up in the kitchen (owner 12/10/2026). Stub spots are ASSUMED: inside the cabinet each one feeds, 6 in up.
# Ordered west to east at the panel so the straight runs under the slab fan out without crossing.
PC_DEPTH, PC_STUB = -0.33, 0.5
for k, (to, x, y, where) in enumerate([
        ("wall oven", 1.0, 43.1, "Up inside the oven tower's base, behind the drawer under the double wall oven (west wall)"),
        ("cooktop", 1.0, 47.0, "Up inside the drawer base under the cooktop (west wall)"),
        ("kitchen island", 11.3, 44.0, "Up inside the island's drawer base, at the back by the beverage fridge bay"),
        ("kitchen sink", 8.9, 51.05, "Up inside the sink base, west side by the dishwasher, clear of the disposal and the RO unit")]):
    xk = round(PNL_X + (k - 1.5) * 0.17, 3)    # 2 in apart: the runs leave at an angle, so 1 3/4 in brings them within a pipe width
    runs.append(dict(id=f"panel_conduit_{k + 1}", name=f"Panel conduit {k + 1} ({to})", category="Electrical", system="electrical", dia=1.315, mat="condensate",
        in_wall=True, points=[[x, y, PC_STUB], [x, y, PC_DEPTH], [xk, 15.262, PC_DEPTH], [xk, 15.262, round((PNL_TOP - PNL_H) / 12, 3)]],
        info=dict(model="1 in PVC conduit, panel to the kitchen under the slab", specs=[["Goes to", to], ["Comes up", where + " (ASSUMED)"]],
                  notes=["Already in the slab (owner 11/30/2026); goes to the " + to + " (owner 12/10/2026). The stub's exact spot and the route under the slab are ASSUMED: "
                         "drawn straight from the panel. Tape where it comes up on the next visit."])))

# ------------------------------------------------------------------ service feed, meter to panel (owner 12/10/2026)
# U-11 puts the meter and disconnect on the east outside wall where the master bedroom's south wall (wall C) meets it.
# The owner's route: in low through the east wall, sweep up through the small bay by the east wall and the first full bay
# (the bedroom's east supply stack moved one bay west to free it), up through the top plates into the truss bay between the
# last two grid trusses, south past the solid truss ends, west along the bottom chords through the first row of web openings,
# then north in the truss bay over the panel (beside the living room 2 supply) and down the wall into the top of the panel.
# The ducts it passes under are strapped up to the deck and the 8 in ones get a short flat oval (see SVC_YX above).
SVC_D = 1.75                                     # 4/0-4/0-4/0-2/0 aluminum SER, about 1 3/4 in (ASSUMED until the electrician picks it)
SVC_R = 0.75                                     # bend radius, about 5 x the cable (NEC 338.24 / 300.34)
SVC_YW = 15.262                                  # wall C centre line
SVC_Z0 = 1.5                                     # enters 18 in up (ASSUMED)
SVC_ZC = round(CEIL + 0.07 + 1.5 / 12 + SVC_D / 24 + 0.01, 3)   # resting on the bottom chords (tools/truss_clash.py's chord line)
SVC_XE = round(stud_bay(41.2, 2) + 0.25, 3)       # in the first full stud bay from the east wall, east half (truss bay 40.76 to 41.89 above)
SVC_XW = round(PNL_X + 0.02, 3)                  # down into the panel; far enough west that its bend is past the solid end of the truss beside it
def _arc(c, r, a0, a1, plane, fixed, n=8):       # plane "xz" (y fixed) or "yz" (x fixed) or "xy" (z fixed)
    out = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n); u, v = c[0] + r * math.cos(t), c[1] + r * math.sin(t)
        out.append([round(u, 3), fixed, round(v, 3)] if plane == "xz" else [fixed, round(u, 3), round(v, 3)] if plane == "yz" else [round(u, 3), round(v, 3), fixed])
    return out
_svc = ([[43.35, SVC_YW, SVC_Z0]]
        + _arc((SVC_XE + SVC_R, SVC_Z0 + SVC_R), SVC_R, 270, 180, "xz", SVC_YW)                    # sweep up in the wall
        + _arc((SVC_YW + SVC_R, SVC_ZC - SVC_R), SVC_R, 180, 90, "yz", SVC_XE)                     # over the plates, heading south
        + _arc((SVC_XE - SVC_R, SVC_YX - SVC_R), SVC_R, 0, 90, "xy", SVC_ZC)                       # turn west just past the solid ends
        + _arc((SVC_XW + SVC_R, SVC_YX - SVC_R), SVC_R, 90, 180, "xy", SVC_ZC)                     # turn north over the panel
        + _arc((SVC_YW + SVC_R, SVC_ZC - SVC_R), SVC_R, 90, 180, "yz", SVC_XW)                     # down into the wall
        + [[SVC_XW, SVC_YW, round(PNL_TOP / 12 - 0.05, 3)]])
runs.append(dict(id="service_feed", name="Service feed, meter to panel", category="Electrical", system="electrical", dia=SVC_D, mat="ser",
    in_wall=True, points=_svc,
    info=dict(model="200 A feeder from the outside meter and disconnect to the breaker panel (ASSUMED 4/0 aluminum SER cable)",
        specs=[["From", "Meter and disconnect on the east outside wall, at the master bedroom's south wall (U-11)"],
               ["To", "Top of the breaker panel in the laundry"],
               ["Route", "In low through the east wall, sweeps up the first full stud bay, through the top plates, south past the solid truss ends, "
                         "west along the bottom chords under the closet and master bath ducts, north over the panel, down into it"],
               ["Length", "About 25 ft inside the house"],
               ["Bends", "About 9 in radius (5 x the cable)"]],
        notes=["The owner's route (12/10/2026). The master bedroom's east low supply stack moved one stud bay west so the cable has the first full bay to itself.",
               "Where it crosses, the ducts are strapped up tight to the attic deck, and the three 8 in runs (family 1 and 2, loft) have a short 10 x 6 in flat oval "
               "over it.",
               "Through the top plates it needs a notch or bore at the south edge where it turns, with a strap like the duct stacks (framer to confirm), "
               "and nail plates where it passes studs.",
               "Cable type, entry height and the bend radius are ASSUMED until the electrician weighs in."])))

items.append(dict(id="server_rack_outlet", name="Server rack outlet, four plugs", category="Outlet", system="electrical", room="Attic", layer="electrical",
    builder="outlet", gangs=2, size=[4.56, 4.5, 0.3], at=[30.257, 14.3, 12.75], facing=270,
    info=dict(model="Two 20 A duplex receptacles in one box (four plugs), on the rack's own circuit (ASSUMED)",
        specs=[["Height", "About 35 in above the attic deck, over the ducts"], ["On", "The attic side of the master bedroom's west wall, east of the rack"], ["Circuit", "Dedicated 20 A, 120 V: nothing but the rack on this breaker (owner, 12/22/2026)"]],
        notes=["Not on U-12: added for the server rack (owner, 11/20/2026), moved with it (12/23/2026). On the north-south wall east of the rack (owner, 12/29/2026) instead of a post on the deck. "
               "The supply trunk and two smaller ducts run between the rack and this wall, so the box sits just above them and the UPS cord crosses over them: allow about 7 ft of cord. "
               "The UPS plugs in here and everything in the rack plugs into the UPS. Four plugs instead of two (owner, 12/22/2026)."],
        placement="Attic, on the wall east of the rack, above the ducts.")))

# ------------------------------------------------------------------ study desktop in the attic rack (owner, 11/29/2026)
# His desktop PC moves into a 4U rack mount case in the server rack, and its three 4K screens, USB and network come down to the study
# desk through one 2 in ENT conduit (blue flexible tubing) with a pull string. It rises in the stud bay the east low return stack used to fill,
# runs south in one truss bay past the solid truss ends, then west across the hall trusses, north of where living 2 and the laundry supply drop in,
# and south in the rack's own cable bay to come up through the deck under it (moved with the rack 12/23/2026).
if PC_ATTIC:
    _t = sorted(x for x in truss_xs((22.6, 10.0, 31.4, 16.0)))
    _cw = CFG["floor_trusses"].get("chord_w_in", 3.5) / 24 + 1.3 / 12          # half a chord plus the conduit's radius
    _sb = (SSB2 - 0.49, SSB2 + 0.49)                                            # the stud bay, less the conduit's radius
    _tb = next((a + _cw, b - _cw) for a, b in zip(_t, _t[1:]) if a + _cw < _sb[1] and b - _cw > _sb[0])
    XC = round((max(_sb[0], _tb[0]) + min(_sb[1], _tb[1])) / 2, 3)             # in both the stud bay and the truss bay above it
    ZBOX = 1.5                                                                  # box centre 18 in up, behind the desk
    ZPC = CEIL + 0.297                                                          # on the bottom chords
    XUP, YUP = round(bay(25.32) - 0.22, 3), 16.7                                # up through the deck under the rack, north of its ethernet
    runs.append(dict(id="study_pc_conduit", name="Desktop cable conduit", category="Low voltage", system="lowvolt.av", dia=2.4, mat="ent",
        points=[[XC, 10.8, CEIL + 0.11], [XC, 10.8, ZPC],   # the drop inside the wall to the box is not drawn (the pipe check counts any run in a wall as a clash)
                [XC, YS2, ZPC], [XUP, YS2, ZPC], [XUP, YUP, ZPC], [XUP, YUP, DECK + 0.2]],
        info=dict(model="2 in ENT flexible conduit with a pull string, study desk to the attic rack",
            price=PRICE_PRIVATE,
            specs=[["Carries", "Three fiber DisplayPort or HDMI cables (one per 4K screen), one fiber USB 3 cable, two Cat 6 (network and a remote power button)"],
                   ["Length", "About 19 ft from the box to the rack. Buy 33 ft (10 m) cables"],
                   ["Route", "Up the study's south wall in the bay the east low return stack used to fill, through the top plate, then west across the hall trusses along the bottom chords and up under the rack"],
                   ["Ends", "Low 2-gang box with a brush plate behind the desk; open end under the rack with a bushing"]],
            notes=["Why (owner, 11/29/2026): the desktop lives in a rack mount case in the attic rack, so the study is quiet and carries no computer heat. "
                   "That let the study drop one supply register and one low return.",
                   "Fiber display cables are plain cables with glass inside: no lag and full 4K at high refresh. They carry no power, so the USB cable ends in a powered hub under the desk. "
                   "Pull the cables one at a time with their connectors staggered; a second conduit or a spare pull string leaves room for later.",
                   "Must go in before drywall. The hole in the top plate is under half the plate's width only for 1-1/4 in conduit or smaller; at 2 in it is more than half, "
                   "so it needs a 16 ga strap like the return stacks (IRC R602.6.1, not drawn). Framer to confirm.",
                   "The box sits on the south wall, about 4 ft south of the desk's end, so the cables run along the floor or a desk cable tray to the desk. ASSUMED position."],
            placement="Study south wall, east of the door, to the attic server rack.")))
    items.append(dict(id="study_pc_box", name="Desktop cable box", category="Low voltage", system="lowvolt.av", room="Bedroom 4 / study", layer="lowvolt",
        builder="wall_box", size=[4.0, 4.5, 0.3], at=[XC, 10.59, ZBOX], facing=0,
        info=dict(model="2-gang low voltage box with a brush plate, end of the desktop cable conduit",
            specs=[["Height", "18 in to the centre"], ["Serves", "Three 4K screens, USB hub, network for the desk"]],
            notes=["The desktop PC lives in the attic server rack (owner, 11/29/2026); its cables come down the 2 in conduit behind this box. Position ASSUMED."],
            placement="Study south wall, east of the door, behind the desk.")))
    next(it for it in items if it["id"] == "server_rack")["gear"].insert(-1, [6, 4, "nas", "4U rack mount desktop PC"])

# ------------------------------------------------------------------ ceiling fans (owner, 11/19/2026): every bedroom, the study and the family room
# Each bedroom fan has an LED light kit and takes the place of that room's ceiling light: one fan rated box per room, which
# is what a vaulted SIP ceiling wants. The baked light fixture goes (meta replace_nodes) and its night light moves to the kit.
# The family room keeps its recessed cans, so its fan has no light. Blades sit about 8 1/2 ft up in the vaulted rooms, at
# least a foot below the ceiling on the low side; in bedroom 3 under the flat 9 ft ceiling the fan hangs on a short rod.
# A fan's "at" is its canopy on the ceiling; size = [blade sweep, canopy to blade plane, both in], slope = ceiling rise per
# foot going north (the north roof falls toward the north wall, the south roof rises toward the clerestory).
_R = CFG["roof"]
_PN, _PS = _R["north_pitch"] / 12, _R["south_pitch"] / 12
_HD = CFG["house"]["depth_y"]
def ceiling_at(x, y):
    if any(a <= x <= c and b <= y <= d for a, b, c, d in FLAT):
        return CEIL, 0.0
    if y <= YC2:
        return _R["north_wall_height"] + y * _PN, -_PN
    return _R["south_wall_height"] + (_HD - y) * _PS, _PS
FAN_META = dict(replace_nodes=[], lights_moved={}, lights_removed=[])
SLOPE_NOTE = ("On the sloped ceiling the fan needs a fan rated box fixed to the roof panel and a canopy that takes the slope (about 18 degrees under the "
              "3.82:12 north roof; most fans allow 30). In a SIP roof the box and the wire chase to it have to be planned with the panel maker before the "
              "panels are cut, because there is no stud cavity to fish a cable through later. ASSUMED until the electrician and the SIP maker agree.")
HA_NOTE = ("For Home Assistant later: a DC fan with a local network control, or a radio remote fan run through a bridge such as Bond, so speed, "
           "direction and the light can be automated. Model ASSUMED.")
def fan(id, room, x, y, sweep, blade_z, light, notes, light_name=None, blades=3, model=None, extra=(), links=(), style=None):
    c, slope = ceiling_at(x, y)
    drop = round((c - blade_z) * 12, 1)
    rod = max(0.0, drop - 9.0)                               # canopy, ball and motor take about 9 in
    low = c - sweep / 24 * abs(slope) - blade_z              # blade tip to the ceiling on the low side
    specs = [["Size", f"{sweep} in, {blades} blades"], ["Blades", f"{blade_z * 12 // 12:.0f} ft {blade_z * 12 % 12:.0f} in above the floor, {low * 12:.0f} in below the ceiling at the low side"],
             ["Downrod", f"About {rod:.0f} in" if rod > 3 else "Close mount on a short rod"], ["Motor", "DC, 6 speeds and reverse, wall control or remote"]]
    if light is True and not any(e[0] == "Built in light" for e in extra):
        specs.append(["Light", "Light kit with E26 sockets and Hue White Ambiance bulbs (tunable white, CRI 80+, about 1,600 lumens in all), the room's ceiling light, bound to the wall switch"])
    specs += list(extra)
    if slope:
        specs.append(["Mount", f"Sloped ceiling, {abs(slope) * 12:.2f}:12"])
    items.append(dict(id=id, name="Ceiling fan" + (" with light" if light else ""), category="Ceiling fan", system="electrical.fans", room=room, layer="fans",
        builder="ceiling_fan", size=[sweep, drop], at=[x, y, round(c, 3)], facing=0, slope=round(slope, 4), blades=blades, light=bool(light), **({'style': style} if style else {}),
        **(dict(light_z=round(blade_z - 0.45, 2), lumens=light) if light and not isinstance(light, bool) else {}),
        info=dict(model=model or (f"{sweep} in DC ceiling fan, matte black with light oak blades" + (", LED light kit" if light else "") + " (ASSUMED)"),
                  **(dict(price=PRICE_PRIVATE, links=[list(l) for l in links]) if links else {}), specs=specs, notes=notes + ([SLOPE_NOTE] if slope else []) + ([] if model else [HA_NOTE]),
                  placement=f"Ceiling of {room}, x {x:.1f} ft, y {y:.1f} ft.")))
    if light_name:
        FAN_META["replace_nodes"] += [f"{light_name} base".replace(" ", "_"), f"{light_name} lens".replace(" ", "_")]   # three.js names, spaces as _
        FAN_META["lights_moved"][light_name] = [x, y, round(blade_z - 0.45, 2)]


# The owner's fan picks (12/7 to 12/11/2026, doc "Efficient Home Assistant ceiling fans"): Minka Aire DC fans, Bond for Home Assistant (speed,
# direction), no fan light in use except over the dining table (owner, 12/8/2026: "just use the fan's light"). The bedrooms and study keep a
# tunable Hue Slim wafer of their own, moved clear of the blades (LIGHT_SHIFT), in place of the old Hue light kits.
# Bedroom fan lights (owner 12/12/2026, card): fixed 3000 K built in fan lights, dimmable from Home Assistant through Bond (the
# Bond integration does on, off and brightness only, no colour temperature), with each room's tunable Hue wafer kept beside them.
# Since 12/25/2026 (owner) the north and west bedrooms have the fan light alone: no wafer, no sconce. The study's wafer went too on 12/28/2026 (owner). The master keeps its own.
_FANLIGHT = ["Built in light", "LED, 3000 K fixed, dimmable, on and off and brightness from Home Assistant through Bond (no colour temperature). The room's tunable Hue wafer stays for tunable white"]
_FANLIGHT_ONLY = ["Built in light", "LED, 3000 K fixed, dimmable, the room's only built in light (owner 12/2026: no ceiling wafer, no sconce). On, off and brightness from Home Assistant through Bond; no colour temperature"]
_SIMPLE = dict(style="simple", model="Minka Aire Simple 44 in, F786-CL (coal), with the K9787L-CL LED light kit, remote RC400 run through a Bond Bridge Pro",
               extra=[_FANLIGHT, ["Light kit", "Minka Aire K9787L-CL, about 1,300 lm, 3000 K, 5 in etched glass (owner 12/12/2026)"], ["Airflow", "About 1,626 CFM at 3.7 W on low (maker's figure); 6 speeds and reverse"], ["Control", "RC400 remote codes learned by the Bond Bridge Pro (Home Assistant)"],
                      ["Slope", "A245 slope kit on the north roof"]],
               links=[["Minka Aire Simple (52 in page; the 44 in is F786-CL)", "https://www.beeslighting.com/products/minka-aire-f787-cl-simple-52-inch-propeller-outdoor-ceiling-fan-with-remote-coal-finish"],
                      ["Minka Aire Simple LED light kit K9787L-CL (Ferguson)", "https://ferguson.com/product/minka-aire-simple-20w-led-light-kit-in-coal-mk9787lcl/7924037.html"]])
# Master bedroom (owner 12/12/2026): a koa wood propeller fan to go with the dark sage walls and brass. He linked the Light Wave 44
# (F845-DK, AC, 3 speeds, reverse by a switch on the motor, fixed 3000 K light); the Twist 52 is the same look with a DC motor,
# 6 speeds and reverse from the remote and Home Assistant (Minka's smart app is Bond inside). Twist shown until he picks.
# In the middle of the room east to west and on the centreline of the bed and the window over it (owner, 12/25/2026; it was at 37.6, 6.6).
# That line is also the middle of the room north to south, within 1/2 in.
_bw = next(o for o in CFG["openings"] if o["id"] == "W60-20 Bed 1 east")
_bwc = (_bw["start"] + _bw["end"]) / 2
fan("fan_bed1", "Bedroom 1", round((31.459 + 42.542) / 2, 3), round(_bwc, 3), 52, 8.5, 1300, style="koa", notes=["In the middle of the room, on the centreline of the bed and the window over it (owner, 12/25/2026). It hangs over the bed, so on a warm night the downdraft reaches it.",
    "Koa wood to go with the dark sage walls and the brass (owner 12/12/2026). His link was the Light Wave 44 in (F845-DK): same look, but AC, 3 speeds and a reverse switch on the motor. Its built in light is a fixed colour (owner 12/12/2026: use it), and the room keeps its tunable wafer."],
    model="Minka Aire Twist 52 in, F678L-DK distressed koa, Smart by Bond (Bond built in), DC, built in 20 W LED light",
    extra=[_FANLIGHT, ["Speeds", "6, reverse from the remote or Home Assistant when stopped"], ["Power", "About 21 W average, 34 W on high (maker's figures)"], ["Slope", "Needs Minka's sloped ceiling adapter on the north roof"]],
    links=[["Minka Aire Twist 52 distressed koa (Lamps Plus)", "https://www.lampsplus.com/p/854F2"], ["Minka Aire Light Wave 44 F845-DK (owner's link)", "https://www.beeslighting.com/products/minka-aire-f845-dk-light-wave-44-inch-modern-propeller-ceiling-fan-with-light-and-remote-distressed-koa-finish"]])
# Both fans hang in the exact middle of the room, drywall to drywall (owner, 12/25/2026).
_SIMPLE_ONLY = dict(_SIMPLE, extra=[_FANLIGHT_ONLY] + _SIMPLE["extra"][1:])
def room_mid(x0, y0, x1, y1):
    return round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3)
fan("fan_bed2", "Bedroom 2", *room_mid(5.924, 0.541, 15.904, 10.606), 44, 8.5, 1300, ["In the middle of the room (owner, 12/25/2026), just off the foot of the bed. 44 in suits a room of about 100 sq ft. "
    "No duct runs in this sloped ceiling: the return grille is high on the south wall, about 5 ft away."], **_SIMPLE_ONLY)
fan("fan_bed3", "Bedroom 3", *room_mid(0.542, 11.001, 11.779, 22.356), 44, 8.15, 1300, ["In the middle of the room (owner, 12/25/2026; it hung 2 1/2 ft further east). On a fan rated pancake box on 2x blocking tight against the "
    "east side of the truss at x 5.99, which is 2 in off the room's middle. Nothing runs above it: the 10 in return is about 1 1/2 ft east, one truss bay over. The supply register moved south "
    "so the blade tips stay about 2 1/2 ft clear of it: blades passing through a register's jet push its air back up and make it sound louder."], **_SIMPLE_ONLY)
fan("fan_study", "Bedroom 4 / study", 27.4, 5.6, 44, 8.5, 1300, [
    "A smaller fan, over the desk chair, in place of the ceiling light. It hangs about 5 ft out from the door wall, where the two supply registers and the "
    "returns are, and the blades are about 2 1/2 ft lower than the registers.",
    "How it helps the air: the supply comes in high at the door wall and throws along the sloped ceiling toward the window, and the returns are in the same wall. "
    "In cooling, forward (downdraft) pulls that supply air down over the chair and the computers before it comes back, and the breeze lets the thermostat sit a "
    "degree or two warmer. In heating, warm air stays up under the high side of the ceiling by the high return; the fan on low in reverse (updraft) turns the "
    "air over the whole room.",
    "Warm air from the computers rises toward the high side, where the high return is. The fan mixes; it does not move air out of the room. The supply and "
    "returns still do that, so this is a companion to the ducts, not a fix for an undersized one."], **_SIMPLE_ONLY)
fan("fan_living", "Living", 23.89, 28.75, 60, 12.5, False, style="dyno", blades=5, model="Minka Aire Dyno XL 60 in, F1001-CL (coal), Bond built in (its light kit left off)",
    extra=[["Airflow", "1,807 CFM at 3.2 W on low, 5,987 CFM at 34.1 W on high (maker's figures)"], ["Downrod", "Up to 72 in; rated for slopes to 18 degrees"]],
    links=[["Minka Aire Dyno XL 60 (Bees Lighting)", "https://www.beeslighting.com/products/minka-aire-f1001-bbr-cl-minka-aire-dyno-xl-60-smart-ceiling-fan-dc-brushed-brass-coal-black"]],
    notes=["Trial fan (owner, 11/19/2026: try one, it may come out later). Centred over the living room "
    "itself, x 16.66 to 31.12 and y 22.87 to 34.62, leaving out the loft side (owner, 11/20/2026). The blade tips pass about 5 in from the flush ceiling "
    "light at x 21.0 in plan, though about 5-1/2 ft below it; if the light flickers through the blades, move that light toward the west wall. The ceiling here is about 18 ft, so it hangs on a rod "
    "with the blades 12 ft 6 in up. In winter, on low in reverse, it pushes the warm air that collects up under this tall ceiling back down to the seating.",
    "Raised from 10 ft (owner, 12/7/2026) so someone sitting at the north end of the loft balcony sees the whole TV under the blades. 12 ft 6 in clears a seated eye "
    "(on the balcony deck or a chair) to every corner of a 70 in TV; a standing eye needs about 13 ft 9 in."])
fan("fan_family", "Dining", 23.9, 43.3, 65, 9.0, 816, style="barn", model="Minka Aire Barn 65 in, F864L-HBZ (heirloom bronze, barnwood blades), Bond built in", blades=10,
    extra=[["Airflow", "3,364 CFM at 4.9 W on low, 8,707 CFM at 50.5 W on high (maker's figures)"],
           ["Built in light", "30 W LED under the motor, about 816 delivered lumens (the maker's sheets disagree), CRI 90, dimmable through Bond, colour temperature picked once with a switch (2700 to 5000 K); not tunable from Home Assistant. The table's light (owner, 12/8/2026)"],
           ["Slope", "Rated for ceilings up to 18 degrees; downrod 10 in included, longer to order"]],
    links=[["Minka Aire Barn 65 (Bees Lighting)", "https://www.beeslighting.com/products/minka-aire-f864l-hbz-barn-65-inch-farmhouse-windmill-smart-ceiling-fan-with-light-and-remote-heirloom-bronze-with-barnwood-blades?variant=40504396251194"]],
    notes=["The owner's pick for the dining table (12/8/2026).","Over the middle of the dining table, the middle of the open kitchen, dining and family room (owner, 12/7/2026: "
    "move the common room fan to the middle of the room, over the dining table). It was between the entry and the family cans at x 36.5, y 42.5. "
    "The nearest ceiling light is the dining can about 4 ft north; the 65 in blade tips stay about 1-1/2 ft clear of it in plan, so they never pass under it. "
    "Blades 9 ft up, about 6-1/2 ft over the table top. It replaces the dining pendant (owner, 12/7/2026). Its built in light is the table light (owner, 12/8/2026: just use the fan's light); "
    "its colour temperature is set once by a switch on the fan."])

# ------------------------------------------------------------------ ceiling lights (owner, 11/20/2026)
# The baked ceiling lights sat level under ceilings that mostly slope, so one edge hung below the drywall, and the old
# flush mounts were domes. Every one is now a slim flat LED wafer (a canless recessed light: a thin trim ring and a flat
# lens), seated on its own ceiling and tilted to it. tools/electrical/ceiling.mjs finds each ceiling's height and slope
# (model/data/ceiling_lights.json); the baked fixture goes (meta replace_nodes) and its night light moves to the wafer.
# The bath 1 lights were baked up in the loft from before the loft went in over the bath; they now sit on its 9 ft ceiling.
_CL_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "ceiling_lights.json")
_CL = json.load(open(_CL_P)) if os.path.exists(_CL_P) else {}
_CL_ROOM = {"Bath1": "Bath 1", "Bath1 shower": "Bath 1 shower", "Bath1 toilet": "Bath 1 toilet", "Bath2": "Bath 2"}
# lights moved off things the clash audit found them on (11/27/2026), plan ft [dx, dy]: the shower light sat on the rain
# head's ceiling arm, the closet 1 light lapped over the closet supply grille
LIGHT_SHIFT = {"Light Bath1 shower 15": [0.0, 1.3], "Light Closet 1 22": [0.15, 0.0],
               "Light Pantry 19": [0.67, 0.0],     # out from under the south supply trunk, which left no room for its box (12/22/2026)
               # bedroom and study wafers, clear of the fan blades by about 1-1/2 ft so the blades do not strobe them (12/11/2026, fans without light kits)
               "Light Bed1 10": [-3.0, 0.0], "Light Study 13": [0.4, 3.4]}
# No wafer in these rooms, the fan light is the room light (owner, 12/25/2026). They still take their can_light number, so no other light's id moves.
LIGHT_DROP = {"Light Bed2 11", "Light Bed3 12", "Light Study 13"}       # the study's: owner, 12/28/2026
PENDANT = CFG["pendant_lights"]
_isl = PENDANT["island"]; _isl_n = int(os.environ.get("ISLAND_PENDANTS") or _isl["count"])      # the variable is for side by side mockups
_isl_ids = {2: [("w", "west"), ("e", "east")], 3: [("w", "west"), ("m", "middle"), ("e", "east")]}[_isl_n]
PENDANT["items"] = [dict(id=i, name=f"Island pendant, {w}", room="Kitchen", x=round(CFG["kitchen"]["island"][0] + (CFG["kitchen"]["island"][2] - CFG["kitchen"]["island"][0]) * (k + 0.5) / _isl_n, 3),
                         y=_isl["y"], bottom=_isl["bottom"]) for k, (i, w) in enumerate(_isl_ids)] + PENDANT["items"]
LIGHT_DROP |= {q["replaces"] for q in PENDANT["items"] if "replaces" in q}      # a pendant hangs there instead (owner, 1/1/2027)
LIGHT_DROP.add("Light Hall 27")      # two wafers, can_light_hall_front_*, and the uplight cove_front_hall do the front hall (owner, 1/1/2027)
# Hood box mockup (owner, 12/1/2026): HOOD_LIGHTS "can" moves the kitchen wafer nearest the cooktop (4.0, 46.0) to x 3.0, y 47.0,
# centred on the hood box about 2-1/2 ft off the wall, so the deep upper shelf's edge shadows the whole box face. The ceiling there
# slopes down to the south, so the wafer drops with it (1 ft south is 0.1667 ft lower).
_HOOD_CAN = "can" in (os.environ.get("HOOD_LIGHTS") or CFG["kitchen"].get("hood", {}).get("lights", "")).replace(" ", "").split(",")
if _HOOD_CAN:
    LIGHT_SHIFT = dict(LIGHT_SHIFT, **{"Light Kitchen 0": [-1.0, 1.0]})
# The lighting plan (owner, 11/29/2026; doc "House lighting and clerestory blinds plan"): Zigbee on Home Assistant, every wall
# switch an Inovelli Blue 2-1 bound straight to its lights (smart bulb mode) so the paddles work with HA down. Smart rooms get the
# Hue Slim 6 in wafer (CRI 90+); closets, pantry, utility and laundry a plain wafer on a switch that cuts real power; anything over
# a shower or tub a plain wet rated wafer (the Hue Slim is IP44, damp only). RGB is used only at the entry and the front door.
LIGHT_PLAN_NOTE = ("Lighting plan 11/29/2026 (owner): Zigbee lights on Home Assistant, wall switches are Inovelli Blue 2-1 in smart bulb mode, bound "
                   "to their lights so on, off and dimming work even with Home Assistant down. Color temperature shifts and scenes need Home Assistant.")
_HUE_LINK = ["Hue Slim 6 in (Philips Hue)", "https://www.philips-hue.com/en-us/p/hue-white-and-color-ambiance-slim-downlight-6-inch/046677609375"]
_JUNO_LINK = ["Juno wafers (Bees Lighting)", "https://www.beeslighting.com/collections/canless-recessed-lighting"]
LIGHT_PRODUCT = {
    "hue": dict(name="Hue Slim downlight, 6 in", dia=6.69,
        model="Philips Hue White and Color Ambiance Slim Downlight 6 in (Zigbee)", price=PRICE_PRIVATE,
        links=[_HUE_LINK], specs=[["Light", "1,200 lm at 4000 K, 720 lm at 2700 K, tunable white plus color"], ["CRI", "90+"], ["Size", "6.69 in across, 1.38 in tall, 6 in cutout, IP44 (damp)"],
                                  ["Control", "Zigbee, bound to the room's Inovelli switch"]],
        notes=["The only Zigbee wafer found with a published CRI of 90+ and a good reliability record. Juno Connect wafers were dropped after Inovelli forum reports of dropouts."]),
    "plain": dict(name="Plain LED wafer, 6 in", dia=6.7,
        model="Juno WF6 5CCT 90 CRI wafer (plain, not smart)", price=PRICE_PRIVATE, links=[_JUNO_LINK],
        specs=[["Light", "About 1,000 lm, color temperature set by a switch on the driver"], ["CRI", "90"], ["Control", "Inovelli Blue in normal mode, cuts real power"]],
        notes=["A pantry, closet or utility light needs no color tuning, and a switch that cuts power is the most reliable there is."]),
    "wet": dict(name="Wet rated LED wafer, 6 in (shower)", dia=6.7,
        model="Juno WF6 90 CRI wafer, wet location listed (plain)", price=PRICE_PRIVATE, links=[_JUNO_LINK],
        specs=[["Light", "About 1,000 lm, fixed color temperature"], ["CRI", "90"], ["Rating", "Wet location, for over the shower"], ["Control", "Its own paddle, Inovelli normal mode"]],
        notes=["The Hue Slim is IP44 (damp), not wet rated, so the light directly over the shower is a plain wet rated wafer."]),
    "garage": dict(name="LED shop light", dia=7.9,
        model="Plain LED shop or wafer fixture, 4000 K, about 2,500 lm (ASSUMED)", price=PRICE_PRIVATE,
        specs=[["Light", "About 2,500 lm, 4000 K"], ["Control", "Inovelli Blue on/off, normal mode"]],
        notes=["Hung flat under the pole barn truss bottom chords."]),
}
def _light_kind(room):
    if room == "Garage": return "garage"
    if room == "Bath1 shower": return "wet"
    if room in ("Pantry", "Utility", "Laundry", "Closet 1"): return "plain"
    return "hue"
# Master shower microcement mockup (owner, 12/11/2026): the wet rated wafer is replaced by two small wall washers and the niche
# strip, [furnishings] wetroom item lights = "wash".
_WR = next((i for i in CFG.get("furnishings", {}).get("items", []) if i.get("type") == "wetroom"), {})
SHOWER_WASH = _WR.get("lights") == "wash"
_n_cl = 0
for _L in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "manifest.json"))).get("lights", []):
    _nm = _L["name"]
    if not _nm.startswith("Light ") or _nm in FAN_META["lights_moved"] or _nm not in _CL:
        continue
    _x, _y = round(_L["pos"][0] / 0.3048, 3), round(-_L["pos"][1] / 0.3048, 3)
    if _nm in LIGHT_SHIFT:
        _x, _y = round(_x + LIGHT_SHIFT[_nm][0], 3), round(_y + LIGHT_SHIFT[_nm][1], 3)
    _z, _sl = _CL[_nm]
    if _nm in LIGHT_SHIFT:                       # a wafer moved north or south follows a sloped ceiling (1 ft south on a 2:12 is 0.1667 ft lower)
        _z = round(_z - LIGHT_SHIFT[_nm][1] * _sl, 3)
    if _L["room"] == "Garage":       # pole barn (owner 11/22/2026): no ceiling, the lights hang flat under the truss bottom chords
        _PB = CFG["garage"].get("pole_barn", {}); _PV1 = (_PB.get("siding_in", 0.75) + 1.5 + _PB.get("post_in", 5.5)) / 12
        _z, _sl = round(G_FLOOR + CFG["garage"]["south_wall_height"] + _PV1 * CFG["garage"]["pitch"] / 12 - 0.05 - 3.5 / 12, 3), 0.0
    if _L["room"] == "Porch":        # the breezeway ceiling is the liner under its one slope roof
        _bz, _sl = _HOUSE_META["breeze_ceiling"]
        _z = round(_bz - _sl * _y, 3)
    _rm = _CL_ROOM.get(_L["room"], _L["room"])
    _ceil = ["Ceiling", f"{_z:.2f} ft" + (f", sloped {abs(_sl) * 12:.2f}:12" if abs(_sl) > 0.001 else ", flat")]
    _n_cl += 1
    if _nm in LIGHT_DROP:
        FAN_META["lights_removed"].append(_nm)
        FAN_META["replace_nodes"] += [f"{_nm} {p_}".replace(" ", "_") for p_ in ("base", "lens", "trim")]
        continue
    _P = LIGHT_PRODUCT[_light_kind(_L["room"])]
    if _nm == "Light Bath1 shower 15" and SHOWER_WASH:     # the shower's wafer gives way to the wall washers below
        FAN_META["replace_nodes"] += [f"{_nm} {p_}".replace(" ", "_") for p_ in ("base", "lens", "trim")]
        continue
    items.append(dict(id=f"can_light_{_n_cl:02d}", name=_P["name"], category="Lighting",
        system="electrical.lighting", room=_rm, layer="lighting", builder="can_light", size=[_P["dia"], 0.5],
        at=[_x, _y, _z], facing=0, slope=_sl,
        info=dict(model=_P["model"], price=PRICE_PRIVATE if _P.get("price") else None, links=_P.get("links", []), specs=_P["specs"] + [_ceil] + ([["Color here", "RGB scenes plus tunable white (entry and front door)"]] if _rm in ("Entry", "Porch") else []),
            notes=_P["notes"] + [LIGHT_PLAN_NOTE, "A wafer light needs only about 1 in of depth, which suits the SIP roof panels where a can would not fit; its wiring and "
                   "box still have to be planned with the panel maker. Positions are the model's lighting plan, not on U-11 (ASSUMED)."],
            placement=f"Ceiling of {_rm}, x {_x:.1f} ft, y {_y:.1f} ft.")))
    FAN_META["replace_nodes"] += [f"{_nm} {p_}".replace(" ", "_") for p_ in ("base", "lens", "trim")]
    FAN_META["lights_moved"][_nm] = [_x, _y, round(_z - 0.3, 2)]

# Hall, between the pocket door and the corner (owner, 11/30/2026): that stretch had no light of its own and the corner
# wafer does not reach round into it. One more Hue Slim on the hall switch, centred in the stretch on the flat 9 ft ceiling.
_P = LIGHT_PRODUCT["hue"]
items.append(dict(id="can_light_hall_mid", name=_P["name"], category="Lighting",
    system="electrical.lighting", room="Hall 2", layer="lighting", builder="can_light", size=[_P["dia"], 0.5],
    at=[14.4, 19.0, 9.0], facing=0, slope=0.0,
    info=dict(model=_P["model"], price=PRICE_PRIVATE if _P.get("price") else None, links=_P.get("links", []), specs=_P["specs"] + [["Ceiling", "9.00 ft, flat"]],
        notes=_P["notes"] + [LIGHT_PLAN_NOTE, "Added 11/30/2026 (owner): the hall between the pocket door and the corner was dark. On the hall switch with the other three hall wafers. Position ASSUMED, not on U-11."],
        placement="Ceiling of the hall between the pocket door and the corner, x 14.4 ft, y 19.0 ft.")))
# Front hall (owner, 1/1/2027): two of the same wafers along its sloped ceiling, a quarter of the way in from each end, besides the uplight.
for _id, _y, _end in (("n", 25.8, "north"), ("s", 31.65, "south")):
    _cz, _cs = ceiling_at(14.248, _y)
    items.append(dict(id=f"can_light_hall_front_{_id}", name=_P["name"], category="Lighting",
        system="electrical.lighting", room="Hall", layer="lighting", builder="can_light", size=[_P["dia"], 0.5],
        at=[14.248, _y, round(_cz, 3)], facing=0, slope=round(_cs, 4),
        info=dict(model=_P["model"], price=PRICE_PRIVATE if _P.get("price") else None, links=_P.get("links", []), specs=_P["specs"] + [["Ceiling", f"{_cz:.2f} ft, sloped {abs(_cs) * 12:.2f}:12"]],
            notes=_P["notes"] + [LIGHT_PLAN_NOTE, "Added 1/1/2027 (owner): two ceiling lights along the front hall besides the uplight, on the same switch. Both need a tall ladder to reach. Positions ASSUMED."],
            placement=f"Front hall ceiling, {_end} end, x 14.2 ft, y {_y:g} ft.")))

# ------------------------------------------------------------------ lighting plan fixtures (owner, 11/29/2026)
# Soft bounced layers, the study camera panels and the motorized shades from the plan doc. All on the Lighting layer.
# Positions are the plan's, ASSUMED until the electrician marks the boxes. Wall faces: study east 31.07, living north
# 22.866, clerestory north 34.616 and south 35.158, bedroom 1 east 42.542, bedroom 2 east 15.904, bedroom 3 east 11.779
# (read off the snapped outlets), north wall inside 0.5417, east siding 43.161.
LIGHTS_ADDED = []
YUJI = ["Yuji CRI MAX 5 in 1 RGBWW strip", "https://store.yujiintl.com/products/cri-max-cri-95-5-in-1-rgbww-full-gamut-led-flexible-strip"]
LM052 = ["BTF-Lighting LM052 (camera flicker test)", "https://www.thesmarthomehookup.com/a-zero-flicker-local-control-analog-led-strip-controller/"]
HUE_A19 = ["Hue White Ambiance A19 2 pack", "https://www.philips-hue.com/en-us/p/hue-white-ambiance-60w-a19-2pack-e26-smart-bulbs/046677590949"]
def light(id, name, room, builder, size, at, facing, model, specs, notes, glow=None, lm=600, price=None, links=None, **kw):
    items.append(dict(id=id, name=name, category="Lighting", system="electrical.lighting", room=room, layer="lighting", builder=builder,
        size=size, at=at, facing=facing, **kw,
        info=dict(model=model, price=PRICE_PRIVATE if price else None, links=links or [], specs=specs, notes=notes + [LIGHT_PLAN_NOTE], placement=f"{room}, x {at[0]:.1f} ft, y {at[1]:.1f} ft.")))
    for g in (glow or []):
        LIGHTS_ADDED.append(dict(at=g, lm=lm, room=room))

# ------------------------------------------------------------------ globe pendants (owner, 1/1/2027), [pendant_lights] in config.toml
# The item's z is the ceiling, like a fan; its box is light_box_pendant_<id>, further down.
_ftin = lambda v: f"{int(round(v * 12, 1) // 12)} ft {round(v * 12, 1) % 12:g} in"
_PEND_WHERE = {"Kitchen": "Over the island, 5 ft above the counter, high enough to see the whole south window and the open shelves under the globes.",
    "Entry": "In place of the ceiling wafer, on the same box and the same switches. It hangs just above the top of the 8 ft front door, because the open door ends right beside it."}
for _p in PENDANT["items"]:
    _cz, _cs = ceiling_at(_p["x"], _p["y"])
    _cord = (_cz - _p["bottom"]) * 12 - PENDANT["globe_in"] - PENDANT["canopy_in"][1]      # canopy to the top of the globe
    assert PENDANT["rod_in"] < _cord <= PENDANT["max_drop_in"], (_p["id"], _cord)
    _ent = _p["room"] == "Entry"
    light(f"pendant_{_p['id']}", _p["name"], _p["room"], "globe_pendant", [PENDANT["globe_in"], round((_cz - _p["bottom"]) * 12, 2)], [_p["x"], _p["y"], round(_cz, 3)], 0,
        "LUSA Lumo Pendant, 14 in, Vintage Brass (DPLU14FWVB)",
        [["Size", "14 in frosted white glass globe, 5 in round canopy, 4.9 lb"], ["Hangs", f"Bottom of the globe {_ftin(_p['bottom'])} above the floor"],
         ["Cord", f"About {_cord:.0f} in from the canopy to the globe, of 72 in at most"], ["Bulb included", "8 W A19, 600 lm, 3000 K dimming to 2200 K, E26 base, not smart"],
         ["Ceiling", f"{_ftin(_cz)}, sloped {abs(_cs) * 12:.2f}:12 (the canopy takes up to 45 degrees)"], ["Rating", "UL listed, damp rated"]],
        ["The owner's pick (1/1/2027). He called the finish bronze; the maker sells Vintage Brass and Matte Black, and his link is the Vintage Brass one.", _PEND_WHERE[_p["room"]],
         "The bulb it comes with dims on an ordinary wall dimmer. The lighting plan keeps the power full on and dims the bulb itself, so there it needs a smart E26 bulb instead" + (" (a color one here, where the plan wants RGB)." if _ent else ".")],
        price=True, links=[["LUSA Lumo Pendant", "https://lusalighting.com/products/lumo-pendant?variant=52327169458492"]], slope=round(_cs, 4), globe=PENDANT["globe_in"], rod=PENDANT["rod_in"],
        canopy=PENDANT["canopy_in"], lumens=PENDANT["lumens"], **(dict(key="Kitchen pendants:island", label="Island pendants") if _p["room"] == "Kitchen" else {}))

# ------------------------------------------------------------------ master shower lights (owner, 12/11/2026)
# Microcement has no grout lines, so the light makes the room: in both of the owner's reference photos the walls glow because
# light grazes them and the niche is lit from inside. Two 2 in wet listed wall washers in the 9 ft ceiling, one about 1 ft off
# the south (niche) wall and one over the bench washing the north wall, plus a wet listed LED strip behind the niche's top edge.
# All 2700 K, CRI 90, on the master bath's shower switch. Faces from make_house: shower x 38.47-42.5, south wall 32.77, bench
# north wall 22.92, niche shelf 3.5 ft, top 4.67 ft.
if SHOWER_WASH:
    _WASH_LINK = ["WAC Aether 2 in invisible wall wash, wet location (example)", "https://build.com/wac-lighting-r2arwl-a/s1523662"]
    _TAPE_LINK = ["WAC InvisiLED Outdoor wet rated tape (example)", "https://cdn.shopify.com/s/files/1/0503/4239/6071/files/invisiled-outdoor-wet-rated-led-tape-light-specification-guide-fix.pdf"]
    _XC = (38.466 + 42.5) / 2
    # Owner 12/11/2026: the four washers placed one per job looked scattered. Now two mirrored rows of three, 1 ft off the long
    # walls and evenly spaced along the shower, each row washing its own wall (west row lights the thermostats, east row the
    # towel warmer); the niche keeps its strip and the rain head sits on the centre line between the rows.
    _ROWS = [(38.466 + 1.0, -0.55, "west"), (42.5 - 1.0, 0.55, "east")]
    _YS = [round(22.918 + (32.772 - 22.918) * (i + 0.5) / 3, 2) for i in range(3)]
    _WASH = [(f"shower_wash_{side[0]}{i + 1}", x, y, ax, 0, 650, f"the {side} wall") for x, ax, side in _ROWS for i, y in enumerate(_YS)]
    for _id, _x, _y, _ax, _ay, _lm, _wall in _WASH:
        items.append(dict(id=_id, name="Wall wash downlight, 2 in, wet rated (shower)", category="Lighting", system="electrical.lighting", room="Bath 1 shower", layer="lighting",
            builder="can_light", size=[2.8, 0.5], at=[round(_x, 3), _y, 9.0], facing=0, slope=0.0, aim=[_ax, _ay, -0.835], beam=40, lumens=_lm,   # beam = HALF angle in lights.js (80 deg cone); 70 sprayed onto the ceiling
            info=dict(model="2 in round trimless wall wash downlight, wet location listed, 2700 K, CRI 90 (e.g. WAC Aether R2ARWL; MOCKUP, model ASSUMED)", price=PRICE_PRIVATE, links=[_WASH_LINK],
                specs=[["Light", "About 850 to 1,150 lm, 2700 K, CRI 90, asymmetric wall wash reflector"], ["Rating", "Wet location (ETL), for over the shower"], ["Aim", f"Washes {_wall} from about 1 ft off it"],
                       ["Control", "Phase dimmable; all six on one Inovelli Blue 2-1 Zigbee dimmer in normal mode (dims them directly, works with Home Assistant down, scenes from HA)"]],
                notes=["Microcement has no grout lines, so grazing light is what shows its trowelled texture and makes the walls glow, as in the reference photos.",
                       "Replaces the 6 in wet rated wafer that was centred over the shower.", LIGHT_PLAN_NOTE],
                placement=f"Shower ceiling, x {_x:.1f} ft, y {_y:.1f} ft.")))
    light("shower_niche_led", "Niche LED strip, wet rated", "Bath 1 shower", "strip_light", [46.0, 0.5, 0.5], [round(_XC, 3), 32.555, 4.64], 0,   # in the top front corner behind the lip of the furred wall (owner 12/23/2026)
          "Wet location listed 24 V LED tape in a small aluminium channel with an opal lens, tucked behind the front edge of the niche top (MOCKUP)",
          [["Strip", "2700 K, CRI 90, about 100 lm per foot (e.g. WAC InvisiLED Outdoor, IP65, wet listed)"], ["Length", "About 3 ft 10 in, wall to wall"],
           ["Driver", "24 V class 2, outside the shower: in the master bath cabinet beside it or in the loft floor, with an access panel. A BTF-Lighting LM052 Zigbee dimmer if it should dim with the room"],
           ["Where", "In a small 45 degree aluminium corner channel (about 1/2 in) on the underside of the niche top, about 1 in back from the wall face, tucked behind a 3/4 in downturned lip and aimed at the back of the niche, so you see the lit bottles and back, never the strip"]],
          ["The lit niche is what the eye goes to in the first reference photo. It also works as a soft night light for the bath on its own.",
           "Schluter's LIPROTEC niche is the tile world's packaged version (UL 2108, IP67, but 3000 K and sized 12 x 20 in), not wall to wall."],
          lm=0, lumens=380, links=[_TAPE_LINK, LM052], key="Bath 1 niche", label="Shower niche light")

# Two thermostats, one per person (owner, 12/11/2026: no digital system; "the two mechanical thermostats makes sense"). Each is a
# Hansgrohe ShowerSelect square thermostatic trim for 2 functions on its own iBox Universal Plus rough with service stops. Each
# person leaves their own valve at their temperature; its two buttons start the rain head or the handheld. The two valves'
# outlets are teed together (a spring check on each branch) so either valve runs either outlet. West wall face x 38.486.
SHOWER_TWO = _WR.get("controls") == "two_thermostats"
if SHOWER_TWO:
    _SS_LINK = ["Hansgrohe ShowerSelect 2 function square thermostatic trim, brushed nickel 15763821", "https://www.supplyhouse.com/Hansgrohe-15763821-ShowerSelect-Thermostatic-Trim-for-2-Functions-Square-Brushed-Nickel-15763821"]
    _IBOX_LINK = ["Hansgrohe iBox Universal Plus rough with service stops 01850181", "https://www.supplyhouse.com/Hansgrohe-01850181-Rough-iBox-Universal-Plus-with-Service-Stops-0-75-01850181"]
    for _id, _y, _who in (("shower_thermostat_a", 27.95, "A"), ("shower_thermostat_b", 28.75, "B")):
        items.append(dict(id=_id, name=f"Shower thermostat {_who} (one per person)", category="Plumbing", system="plumbing.shower", room="Bath 1 shower", layer="appliances",
            builder="shower_thermostat", size=[6.1, 6.1, 3.0], at=[38.486, _y, 3.746], facing=90,
            info=dict(model="Hansgrohe ShowerSelect thermostatic trim for 2 functions, square, brushed nickel (15763821) on an iBox Universal Plus rough with service stops (01850181)",
                price=PRICE_PRIVATE, links=[_SS_LINK, _IBOX_LINK],
                specs=[["Plate", "155 mm (6 1/8 in) square, centre 4 ft up"], ["Buttons", "Two Select push buttons: rain head, handheld (on and off only, full flow)"],
                       ["Thermostat", "Wax cartridge holds the set temperature; 100 F safety stop, adjustable limit"], ["Flow", "About 6.6 gpm upper outlet, 6 gpm lower at 45 psi (25 and 23 l/min at 3 bar)"],
                       ["Rough", "iBox Universal Plus, 3/4 in inlets, 2 outlets, service stops behind the trim"]],
                notes=[f"Thermostat {_who}: one person leaves this one at their temperature; pressing either button starts that outlet at that temperature.",
                       "Both valves feed both outlets: each valve's rain outlet and handheld outlet tee into one line each, with a 1/2 in spring check valve on every branch so one valve can never push water back through the other.",
                       "Purely mechanical: no power, no app, nothing to fail but a cartridge. Running both at once mixes the two temperatures at the head.",
                       "MOCKUP (owner, 12/11/2026). Plumber to confirm the teed outlets before rough in."],
                placement=f"Shower west wall, y {_y:.2f} ft, centre 4 ft up.")))
    items.append(dict(id="shower_handshower", name="Handshower on a slide bar", category="Plumbing", system="plumbing.shower", room="Bath 1 shower", layer="appliances",
        builder="hand_shower", size=[5.0, 30.0, 6.0], at=[38.486, 30.55, 3.2], facing=90, holder_in=22,
        info=dict(model="Hansgrohe Raindance Select S 120 3-jet handshower, 2.0 gpm (04529820) on a Unica S 24 in wall bar with 63 in Techniflex hose (28632820), brushed nickel; round wall outlet with check valve",
            price=PRICE_PRIVATE, links=[["Raindance Select S 120 handshower (hansgrohe)", "https://www.hansgrohe-usa.com/articledetail-raindance-select-s-handshower-120-3-jet-2-0-gpm-04529820"],
                                        ["Unica S 24 in wall bar with hose", "https://www.supplyhouse.com/Hansgrohe-28632820-Unica-Wallbar-S-24-Brushed-Nickel-28632820"]],
            specs=[["Head", "4 3/4 in round, three sprays (rain, massage, mixed), Select button on top to switch"], ["Bar", "24 in, bottom bracket about 3 ft 7 in up, top about 5 ft 7 in"], ["Hose", "63 in"]],
            notes=["Same maker and finish as the thermostats, so the trims match.", "Fed from both thermostats' handheld outlets, teed behind the wall."],
            placement="Shower west wall, south of the valves, y 30.55 ft.")))

# study camera panels: east wall either side of the monitor, north one the key (window side), south one the fill
for _id, _y, _role in (("study_panel_key", 1.6, "Key"), ("study_panel_fill", 5.4, "Fill")):
    light(_id, f"Camera soft panel, {_role.lower()}", "Bedroom 4 / study", "soft_panel", [12, 40, 2.5], [31.07, _y, 3.33], 270,
          "Plug in soft panel, hung on the wall after the build: about 2.5 m of CRI 95 strip in rows behind a deep opal diffuser, oak frame",
          [["Role", f"{_role} light" + (", window side, about twice the fill" if _role == "Key" else ", south side, about half the key")], ["Size", "12 in wide, 40 in tall, centre 5 ft up for sitting or standing"],
           ["Light", "About 2,800 lm of white, 2700 to 6500 K"], ["CRI", "95+, R9 90, TLCI 97 (Yuji datasheet)"], ["Driver", "BTF-Lighting LM052 Zigbee, no camera banding in testing"], ["Power", "Plugs into a wall outlet, not on the wiring plan (owner 12/22/2026)"]],
          ["You face east at the desk; the camera looks west. Each panel sits about 2 ft to the side of your face line at about 3 ft, roughly 35 degrees off camera, "
           "which is where a face key belongs. The 10.8 ft sloped ceiling is too steep for that.", "Bound to the study switch; a double tap runs the On camera scene in HA. "
           "About 4500 to 5000 K for calls, 3500 K or warmer in the evening.", "The LM052 was the only Zigbee controller in The Smart Home Hookup's 15 controller camera test with "
           "no banding at any dim level (its PWM was too fast for their meter). It always powers on to on, which suits smart bulb mode."],
          glow=[[30.5, _y, 5.0]], lm=900 if _role == "Key" else 500, price=PRICE_PRIVATE, links=[YUJI, LM052])

# living room ceiling coves: two runs facing each other, both about 15 ft up, washing the sloped ceiling (owner 11/29/2026: both)
_cove_specs = [["Strip", "Yuji CRI 95 strip, white channels, 2700 to 6500 K"], ["Driver", "BTF-Lighting LM052 Zigbee, one per run"], ["Length", "About 13 ft 5 in"]]
# Slim ledge (owner 11/30/2026: the 6 x 6 in trough read as a bulky crown): a 3 1/2 in shelf with a 3/4 in upstand at its front
# edge, 1 1/2 in tall in all, on a small cleat. The strip sits in a 45 degree corner channel where the shelf meets the wall, so the
# upstand hides it from anyone below while the light clears it from about 10 degrees above level and reaches the whole slope.
_cove_profile = ["Profile", "3 1/2 in deep, 1 1/2 in tall: 1x4 shelf, 3/4 in upstand at the front, 3/4 in cleat under it (ASSUMED build)"]
light("cove_living_north", "Ceiling cove, living room north wall", "Living", "cove", [161, 1.5, 3.5], [23.9, built_face(22.866, "y", 23.9), 14.875], 180,
      "Slim painted wood ledge, open on top, CRI 95 LED strip in a corner channel aimed up the slope", _cove_specs + [_cove_profile, ["Height", "Top at 15 ft, about 15 in under the ceiling (16.3 ft here)"]],
      ["Lights the sloped ceiling from its low side, so the whole ceiling becomes one big soft source. Needs the same tall ladder as the wafers.",
       "Faces the clerestory ledge run, so the slope glows evenly from both ends."], glow=[[20.5, 23.3, 15.4], [27.3, 23.3, 15.4]], lm=1000, links=[YUJI, LM052])
light("cove_living_clerestory", "Ceiling cove, living room clerestory wall", "Living", "cove", [161, 1.5, 3.5], [23.9, 34.616, 15.208], 0,
      "Slim painted wood ledge just under the clerestory sills, CRI 95 LED strip in a corner channel aimed up and north", _cove_specs + [_cove_profile, ["Height", "Top at 15 ft 4 in, 8 in under the 16 ft window sills"]],
      ["Washes the high side of the slope back toward the north wall run."], glow=[[20.5, 34.1, 15.6], [27.3, 34.1, 15.6]], lm=1000, links=[YUJI, LM052])

# Front hall: the same ledge on the short south wall, low down over the 8 ft opening to the kitchen (owner, 1/1/2027: light the
# ceiling and bounce the light down, nothing in front of the window, on the short wall, and low so it lights the whole ceiling evenly
# and some of the walls). Its cable comes out just over the opening's header and the 9 ft plates, which are solid. Two ceiling wafers share its switch.
light("cove_front_hall", "Ceiling uplight, front hall", "Hall", "cove", [49, 2.5, 5.5], [14.248, 34.616, 9.208], 0,
      "Two lensed 24 V LED bars with a 30 degree beam on a painted wood ledge over the opening to the kitchen, aimed north at the ceiling",
      [["Light", "Design basis JESCO DL-FLEX2-BEAM-3030, 3000 K, CRI 90+, 30 x 30 degree lens on every LED; two 12 in lengths, about 1,200 lm and 12 W together (not bought yet)"], ["Aim", "Each in its own channel on adjustable brackets: one tipped 55 degrees from straight up for the far end, one 20 degrees for the near end; set the final aim by eye"],
       ["Ledge", "4 ft 1 in, side to side on the south wall; 5 1/2 in deep, 2 1/2 in tall (ASSUMED build)"], ["Height", "Top at 9 ft 5 in, as low as it goes without drilling the header over the opening; the ceiling is 16 to 20 ft here"],
       ["Driver", "24 V DC supply, 20 W or more, and the same Zigbee strip controller as the other ledges"]],
      ["The owner's ask (1/1/2027): wash the ceiling and let it bounce the light down, keep the high window clear, and no hot spots on the walls beside the light.",
       "Why a lens: a plain LED strip throws light in every direction, so it burned bright patches on the walls next to it. The lens has to be on each LED: a channel with a long lens strip only narrows the beam one way and still burns the side walls.",
       "Glare: the front lip hides the bar's lens from any eye below about 9 1/2 ft, so nobody walking through sees it, only the lit walls and ceiling."],
      glow=[[14.25, 34.1, 9.6]], lm=900, lumens=1200, bar=dict(len=12, pitch=14, out=2.25, tilts=[55, 20], reach=24))

# kitchen task strip under the fridge wall uppers
light("kitchen_undercab", "Under cabinet light, fridge wall", "Kitchen", "strip_light", [54.4, 0.5, 0.7], [9.225, 35.96, 4.56], 180,
      "CRI 95 tunable LED strip in an aluminium channel with an opal lens, under the upper cabinets", [["Strip", "Yuji CRI 95 strip, 2700 to 6500 K"], ["Driver", "BTF-Lighting LM052 Zigbee"], ["Length", "About 4 ft 6 in, under both uppers"]],
      ["High CRI where food color matters. On the kitchen switch's config button, or its own paddle."], glow=[[9.2, 36.3, 4.3]], lm=500, links=[YUJI, LM052])

# Hood box blend mockups (owner, 12/1/2026): lights that even out the wall round the drywall box over the cooktop, which
# catches the pendants and stands out. HOOD_LIGHTS env or [kitchen.hood] lights, a comma list of:
#   shelf  LED strip under the open shelves, routed into the solid oak 2 in off the wall, the wire through the shelf's back edge into
#          the wall behind it, so the wall between the shelves gets as much light as the box face
#   wash   two adjustable gimbal wafers about 2-1/2 ft off the cooktop wall, tipped 35 degrees toward it
_HL = set(filter(None, (os.environ.get("HOOD_LIGHTS") or CFG["kitchen"].get("hood", {}).get("lights", "")).replace(" ", "").split(",")))
if "shelf" in _HL:
    _SU, _SL, _WX, _SY = 7.15, 5.535, 0.5417 + 2 / 12, 51.458 - 2 / 12      # upper and lower shelf undersides, strip line off each wall
    for _id, _fc, _a, _b, _z, _note in (("shelf_led_up_n", 90, 44.55, 45.15, _SU, "Under the upper shelf, between the oven tower and the hood box."),
                                         ("shelf_led_up_s", 90, 48.8, 50.5, _SU, "Under the upper shelf, between the hood box and the corner."),
                                         ("shelf_led_up_sink", 180, 0.62, 6.62, _SU, "Under the upper shelf on the sink wall."),
                                         ("shelf_led_lo_s", 90, 48.9, 50.5, _SL, "Under the lower shelf, south of the hood."),
                                         ("shelf_led_lo_sink", 180, 0.62, 6.62, _SL, "Under the lower shelf on the sink wall.")):
        _len = _b - _a
        _at = [_WX, (_a + _b) / 2, _z] if _fc == 90 else [(_a + _b) / 2, _SY, _z]
        light(_id, "Under shelf LED strip", "Kitchen", "strip_light", [round(_len * 12, 1), 0.5, 0.5], [round(v, 3) for v in _at], _fc,
              "CRI 95 LED strip in a shallow aluminium channel routed into the underside of the solid oak shelf, opal lens flush", [["Strip", "Yuji CRI 95 strip, 2700 to 6500 K, dimmed to about 50 lm per foot"], ["Where", "2 in off the wall, so it washes the wall below the shelf"],
              ["Wiring", "A 1/4 in slot in the shelf's back edge carries the wire straight into the wall behind it; nothing shows"], ["Driver", "BTF-Lighting LM052 Zigbee, shared with the fridge wall strip"]],
              [_note, "Mockup (owner, 12/1/2026): lifts the wall between the shelves so the hood box does not stand out."], lm=0, lumens=round(50 * _len), links=[YUJI, LM052])
if "wash" in _HL:
    for _id, _y in (("can_light_wash_n", 45.4), ("can_light_wash_s", 48.6)):
        _z = round(11.99 - (_y - 46.0) * 0.1667 - 0.01, 3)
        items.append(dict(id=_id, name="Adjustable wall wash wafer, 4 in", category="Lighting", system="electrical.lighting", room="Kitchen", layer="lighting",
            builder="can_light", size=[5.0, 0.6], at=[3.0, _y, _z], facing=0, slope=0.1667, aim=[-0.574, 0, -0.819], beam=50, lumens=700,
            info=dict(model="4 in canless gimbal wafer, tilts up to 35 degrees (ASSUMED model)", price=PRICE_PRIVATE, links=[], specs=[["Aim", "35 degrees toward the cooktop wall"]],
                notes=["Mockup (owner, 12/1/2026): washes the cooktop wall so the hood box is not the brightest thing on it.", LIGHT_PLAN_NOTE],
                placement=f"Kitchen ceiling, x 3.0 ft, y {_y} ft.")))
if "corner" in _HL:
    # The owner, 12/1/2026: a spot for each front corner of the box, out on the 45 degree line from the wall and up on the ceiling so
    # it shines down at about 45 degrees, lighting the curved side and the face together so the side does not fall into shadow.
    import math as _mm
    _tz, _tx = 6.4, 0.5417 + 1.281 + 0.125                    # mid height of the box, its front (draft face, half way up)
    # the south one stops 8 in short of the sink wall, so it comes in about 35 degrees off square instead of 45
    for _id, _ty, _sg, _off in (("can_light_corner_n", 45.984, -1, 4.0), ("can_light_corner_s", 48.016, 1, 2.8)):
        _x, _y = _tx + 4.0, _ty + _sg * _off
        _z = round(11.99 - (_y - 46.0) * 0.1667 - 0.01, 3)
        _a = [_tx - _x, _ty - _y, _tz - _z]; _n = _mm.sqrt(sum(v * v for v in _a)); _a = [round(v / _n, 4) for v in _a]
        items.append(dict(id=_id, name="Adjustable spot wafer, 4 in", category="Lighting", system="electrical.lighting", room="Kitchen", layer="lighting",
            builder="can_light", size=[5.0, 0.6], at=[round(_x, 3), round(_y, 3), _z], facing=0, slope=0.1667, aim=_a, beam=36, lumens=450,
            info=dict(model="4 in canless gimbal wafer, 35 to 40 degree beam, tilts up to 45 degrees (ASSUMED model)", price=PRICE_PRIVATE, links=[],
                specs=[["Aim", "At the hood box's front corner, about 45 degrees down and 45 degrees off the wall"]],
                notes=["Mockup (owner, 12/1/2026): lights the side and the face of the hood box evenly so its curved side does not go dark.", LIGHT_PLAN_NOTE],
                placement=f"Kitchen ceiling, x {_x:.1f} ft, y {_y:.1f} ft.")))

# wall sconces with E26 smart bulbs, on the room's always hot circuit, bound to the room switch. None on the dining side of the clerestory
# wall: the barn door leaves slide over that wall when open. Bedside ones sit above the table lamps (centre about 5 ft 3 in).
_sc = ("Wall sconce, black arm and linen drum shade, E26 socket (style to pick)", [["Bulb", "Hue White Ambiance A19, tunable, 810 lm, CRI 80+"], ["Control", "Bound to the room switch with the wafers"]],
       ["Soft light at eye level: Evening scenes lean on sconces, lamps and the coves with the wafers low or off. Box goes in before drywall."])
# The master bedroom's pair is centred on the window over the bed, like the bed itself (owner 12/25/2026)
for _id, _rm, _x, _y, _z, _f, _note in (
        ("sconce_living_w", "Living", *((20.0, built_face(22.866, "y", 20.0)) if LEDGE else (24.2, built_face(22.866, "y", 24.2))), 5.25, 180,
         "Between the hall pocket door and the foot of the loft stair, lighting the first treads (moved from x 24.2, where the treads now pass, owner 12/21/2026). Moved about 1 1/2 ft east 12/23/2026: the hall pocket door slides into the wall where its box was. Its box shares a stud bay with the light switch and outlet under it." if LEDGE else "Over the couch, west of the picture."),
        ("sconce_living_e", "Living", 28.6, built_face(22.866, "y", 28.6), 5.25, 180, "Over the couch, under the loft stair's ledge." if LEDGE else "Over the couch, east of the picture."),
        ("sconce_bed1_n", "Bedroom 1", 42.542, round(_bwc - 3.45, 3), 4.75, 270, "Bedside, over the north nightstand, reading height. The pair is centred on the window over the bed."),
        ("sconce_bed1_s", "Bedroom 1", 42.542, round(_bwc + 3.45, 3), 4.75, 270, "Bedside, over the south nightstand, reading height. The pair is centred on the window over the bed.")):   # the north and west bedrooms have none (owner, 12/25/2026)
    _fx, _fy = {180: (0, 0.5), 270: (-0.5, 0)}[_f]
    light(_id, "Wall sconce", _rm, "sconce", [6, 10, 7], [_x, _y, _z], _f, _sc[0], _sc[1], [_note] + _sc[2],
          glow=[[round(_x + _fx, 2), round(_y + _fy, 2), round(_z + 0.5, 2)]], lm=400, price=PRICE_PRIVATE, links=[HUE_A19])

# Closet lights (owner, 12/22/2026): one on the wall over the door, inside the closets of the north and west bedrooms. Each uses the
# switch U-11 already shows beside that closet's door, which had no light on it. The box sits over the door header, under the top plates.
_CLZ = 8.15
for _id, _rm, _nm, _x, _y, _f, _sw in (
        ("closet_light_north", "Closet 2", "north bedroom", 5.5286, 3.02, 270, "elec_switch_10"),
        ("closet_light_west", "Closet 3", "west bedroom", 3.03, 10.6056, 0, "elec_switch_09")):
    light(_id, f"Closet light, {_nm}", _rm, "closet_light", [12, 4.5, 2.5], [_x, _y, _CLZ], _f,
          "Slim LED closet light with an enclosed lens, wall mounted (style to pick)",
          [["Light", "About 1,000 lm, 3000 K, CRI 90 (ASSUMED)"], ["Height", "8 ft 2 in to its bottom, over the door"], ["Control", "The switch beside the closet door, as on U-11"]],
          ["Asked for by the owner 12/22/2026. Size, height and style ASSUMED. Electrical code wants an enclosed LED here at least 12 in from the space shelves and clothes take up, so keep the top shelf back from it."],
          lumens=1000)
CLOSET_SWITCH = {"elec_switch_10": "Closet 2", "elec_switch_09": "Closet 3"}

# bathroom vanity lights (owner 12/1/2026: sconces at every vanity, brass hardware in the bathrooms). Satin brass with an opal
# glass cylinder, same family in all three, flanking the mirrors (owner 12/1/2026: on the sides, not a bar over the top).
# The hall bath vanity runs into its south wall, so its mirror is 24 in wide to leave room for the south sconce.
# at = the back of the fixture on the wall, z its bottom; the glass centre is about 5 1/2 in up and 5 in out.
HALL_METAL = next((h.get("hardware") for h in CFG["furnishings"]["bath_hardware"] if h["id"] == "towel_bar_bath2"), "nickel")
_bsc = ("Bathroom wall sconce, satin brass, opal glass cylinder, E26 socket, damp rated (style to pick)",
        [["Bulb", "Hue White Ambiance A19, tunable, 810 lm, CRI 80+"], ["Finish", "Satin brass, to match the bathroom hardware"], ["Height", "Glass centre about 5 ft 5 in, near eye level"],
         ["Control", "Bound to the bathroom's switch with the ceiling light"]],
        ["Side light at face height either side of the mirror, so no shadows under the eyes and chin like a ceiling light alone gives. Boxes go in before drywall."])
for _id, _rm, _x, _y, _z, _f, _note in (
        ("sconce_powder_n", "Powder", 5.914, 29.135, 4.95, 90, "Guest bath, north of the mirror over the vanity."),
        ("sconce_powder_s", "Powder", 5.914, 31.555, 4.95, 90, "Guest bath, south of the mirror, toward the toilet."),
        ("sconce_bath2_n", "Bath 2", 22.581, 7.523, 4.95, 270, "Hall bath, north of the mirror over the vanity."),
        ("sconce_bath2_s", "Bath 2", 22.581, 10.189, 4.95, 270, "Hall bath, south of the mirror. The vanity runs into the south wall, so this one sits about 5 in off the corner, beside the 24 in mirror (owner 12/1/2026: sconces at the sides, not a bar over the top; mirror made bigger 12/22/2026).")):
    _fx, _fy = {90: (0.45, 0), 180: (0, 0.45), 270: (-0.45, 0)}[_f]
    _hall = _rm == "Bath 2"                                  # the hall bath's sconces follow its towel bar: nickel (owner 12/22/2026) or brass
    _nk = _hall and HALL_METAL == "nickel"
    light(_id, "Vanity sconce", _rm, "sconce", [5, 11, 6], [_x, _y, _z], _f, _bsc[0].replace("satin brass", "brushed nickel") if _nk else _bsc[0],
          [[k, v.replace("Satin brass", "Brushed nickel") if _nk else v] for k, v in _bsc[1]], [_note] + _bsc[2], style="bath", **(dict(finish="nickel" if _nk else "hall_brass") if _hall else {}),
          glow=[[round(_x + _fx, 2), round(_y + _fy, 2), round(_z + 0.45, 2)]], lm=400, price=PRICE_PRIVATE, links=[HUE_A19])

# master vanity (owner 12/12/2026, his Ferguson link): Capital Lighting Alyssa 651721AD in aged brass, a 20 1/2 in vertical bar
# with two faux alabaster glass cylinders, one either side of each brass framed mirror (three in all). Mirrors 20 in wide so
# each sconce has about 2 in of wall to the frames. at = the back plate on the drywall face (x 31.633), z the bottom; the
# collar between the two glasses is at about 64 in, near eye level.
_ALY = ("Capital Lighting Alyssa 651721AD, 2 light vertical bath bar, aged brass, faux alabaster glass",
        [["Size", "20 1/2 in tall, 5 in wide, 5 in out from the wall, 5 in round back plate"], ["Bulbs", "Two E26 (not included): Hue White Ambiance A19, tunable white, Zigbee"],
         ["Rating", "Damp location, dimmable"], ["Height", "Collar between the glasses at about 64 in, near eye level"],
         ["Control", "Bulbs bound to the master bath's Inovelli switch (smart bulb mode): on, off and dim work with Home Assistant down; HA sets the colour temperature"]],
        ["Fit check when it arrives: the glass is 3 1/4 in across, an A19 bulb is 2 3/8 in, so it should drop in; confirm the opening at the glass end.",
         "Box centred at the collar height, before drywall. Mount vertically (it can also go horizontal)."])
_ALY_LINKS = [HUE_A19, ["Capital Lighting Alyssa 651721AD (Ferguson)", "https://www.fergusonhome.com/capital-lighting-651721/s1980053"]]
MASTER_WIDE = len(MED_M) == 1                                 # one wide cabinet: a sconce either side, none in the middle and no light on top (owner 1/1/2027)
_so = (MED_M[0]["w_in"] / 2 + 36.5) / 24 if MASTER_WIDE else 0  # each halfway between the cabinet and the side wall (73 in apart)
for _id, _y, _note in (("sconce_bath1_n", round(25.9075 - _so, 3), "Master bath, north of the medicine cabinet."),
                       ("sconce_bath1_s", round(25.9075 + _so, 3), "Master bath, south of the medicine cabinet.")) if MASTER_WIDE else (("sconce_bath1_n", 23.22, "Master bath, north end of the vanity, outside the north mirror."),
                       ("sconce_bath1_m", 25.9075, "Master bath, between the two mirrors."),
                       ("sconce_bath1_s", 28.595, "Master bath, south end of the vanity, outside the south mirror.")):
    light(_id, "Vanity sconce", "Bath 1", "sconce", [5, 20.5, 5], [31.633, _y, 4.48], 90, _ALY[0], _ALY[1], [_note] + _ALY[2], style="alyssa",
          glow=[[round(31.633 + 0.46, 2), _y, round(4.48 + 20.5 / 24, 2)]], lm=700, price=PRICE_PRIVATE, links=_ALY_LINKS)

# front door lantern, south of the entry door on the east wall
# matched pair either side of the front door (owner 11/29/2026: two of the same kind or one, never two kinds)
for _id, _y, _side in (("porch_lantern", 42.05, "south"), ("porch_lantern_n", 36.85, "north")):
    light(_id, f"Front door wall light, {_side}", "Porch", "porch_lantern", [7, 11, 7], [43.161, _y, 5.6], 90,
          "Philips Hue Lucca outdoor wall light, black (Zigbee, RGB plus white)", [["Light", "810 lm, RGB scenes plus white"], ["CRI", "80+"], ["Rating", "IP44"]],
          ["RGB at the front door (owner 11/29/2026). One of a matched pair flanking the door, both on the porch switch."], glow=[[43.7, _y, 6.0]], lm=500, price=PRICE_PRIVATE,
          links=[["Hue Lucca outdoor wall light", "https://www.philips-hue.com/en-us/p/hue-white-and-color-ambiance-lucca-outdoor-wall-light/046677609603"]])

# motorized roller shades, PoE: one Cat6 each from the attic rack (owner 12/28/2026, was Zigbee with 12 V DC)
_CLR = CFG["clerestory"]
SW_CLR = ["SmartWings hardwired 100% blackout roller shade", "https://www.smartwingshome.com/collections/hardwired-shades/products/smartwings-hardwired-motorized-roller-shades-100-blackout-essential"]
SW_PANEL = ["SmartWings PoE shades (Matter over Ethernet)", "https://www.smartwingshome.com/pages/the-worlds-first-poe-matter-over-ethernet-motor"]
_sh_notes = ["One Cat6 from the PoE switch in the attic rack carries power and control. No 120 V or 12 V wire at the window. Any 802.3af PoE port is enough; keep each run under 80 m (262 ft).",
             "Joins Home Assistant as a Matter device. With HA down the SmartWings radio remote still drives it; the remote also sets speed and end stops.",
             "Shown outside mount on the wall face above the casing, partly lowered. Prices need a quote by size."]
for _k in range(_CLR["count"]):
    _cx = round(_CLR["first_center_x"] + _k * _CLR["spacing"], 3)
    _over = "Living" if 16.66 <= _cx <= 31.12 else ("Loft" if _cx > 31.12 else ("Hall 1" if _cx > 12.12 else "Attic"))
    if _over == "Attic":                         # The owner 12/1/2026: no shades on the windows that light the attic
        continue
    items.append(dict(id=f"shade_clerestory_{_k + 1}", name=f"Clerestory shade {_k + 1}", category="Window shade", system="electrical.shades", room=_over, layer="lighting",
        builder="roller_shade", size=[_CLR["width"] * 12 + 3, 3.5, 3.75], at=[_cx, 34.616, _CLR["head"] + 0.32], facing=0, drop_in=8, full_drop=round((_CLR["head"] - _CLR["sill"]) * 12 + 1.5, 2),
        blackout=True,
        info=dict(model="SmartWings Hardwired Motorized Roller Shade, 100% Blackout Essential, PoE motor (Matter over Ethernet)", price=PRICE_PRIVATE,
                  links=[SW_CLR, SW_PANEL], specs=[["Window", f"W30-30 awning, sill {_CLR['sill']:.0f} ft, head {_CLR['head']:.0f} ft"], ["Fabric", "100% blackout (owner 12/11/2026: dark living room for TV; partial light by stopping partway). Light color facing out to reflect south sun"], ["Mount", "Outside mount, lapping the casing about 3 in each side to cut edge light"],
                                             ["Group", "The clerestory shades move together on a sun and temperature schedule (none on the attic windows)"]],
                  notes=_sh_notes + [
                      "Openers: prewired now (24 V plus a control cable to each head, and a rain sensor run); actuator hardware picked later. Rain must close them without HA."],
                  placement=f"Clerestory wall, window centred at x {_cx:.2f} ft.")))
for _id, _nm, _rm, _o, _w in (("shade_study", "Study window shade", "Bedroom 4 / study", "W30-46 Study", 40), ("shade_bed1", "Master window shade", "Bedroom 1", "W60-60 Bed 1", 76)):
    _op = next(o for o in CFG["openings"] if o["id"] == _o)
    items.append(dict(id=_id, name=_nm, category="Window shade", system="electrical.shades", room=_rm, layer="lighting", builder="roller_shade",
        size=[_w, 3.5, 3.75], at=[round((_op["start"] + _op["end"]) / 2, 3), 0.5417, round(_op["head"] + 0.32, 3)], facing=180, drop_in=6, blackout=True, full_drop=round((_op["head"] - _op["sill"]) * 12 + 1.5, 2),
        info=dict(model="SmartWings Hardwired Motorized Roller Shade, 100% Blackout Essential, PoE motor (Matter over Ethernet)", price=PRICE_PRIVATE, links=[SW_CLR, SW_PANEL],
                  specs=[["Window", f"{_o.split()[0]} casement"], ["Fabric", "Blackout (owner 11/29/2026)"],
                         ["Scene", "Closes for the On camera scene" if _id == "shade_study" else "Closes at bedtime, opens on a wake up scene"]],
                  notes=_sh_notes + ["Outside mount clears the casement crank; Sierra Pacific's Encore folding handle may also allow an inside mount."],
                  placement=f"North wall, over the {_o.split()[0]} window.")))
FAN_META["lights_added"] = LIGHTS_ADDED

# ------------------------------------------------------------------ study temperature sensor
# The booster fan, motorized damper and their outlet box were removed (owner, 11/19/2026): two wall registers carry the load on
# their own. The sensor spot stays, because it shows whether the fixed airflow is right and is what a later motorized damper would use.
items += [
 dict(id="study_temp_sensor", name="Study temperature sensor spot", category="Controls", system="controls", room="Bedroom 4 / study", layer="mechanical",
      builder="wall_box", size=[2.75, 2.75, 0.9], at=[23.04, 8.6, 4.9], facing=90, sensor=True,
      info=dict(model="Wall temperature sensor for Home Assistant, battery or low voltage (ASSUMED)",
        specs=[["Height", "About 5 ft, the thermostat height"], ["Where", "West wall by the door, away from the desk, the window and the supply jets"]],
        notes=["A low voltage cable or a box here at rough in keeps the option of a wired sensor. A battery Zigbee or Thread sensor works with no wiring.",
               "For Home Assistant later: it shows how far the study runs from the thermostat's reading with the computers on, which says how to set the two hand "
               "dampers each season, and it is the input a motorized damper would need if one is added in the attic."])),
]

# ------------------------------------------------------------------ electrical and low voltage (sealed sheets U-11 and U-12)
# Device positions were read from the vector symbols on the architect's sealed utility plans (06/14/2026) by tools/extract_electrical.py,
# into model/data/electrical_plan.json. Plain outlets sit at 16 in per the U-11 legend (owner, 11/19/2026); the labelled
# ones (44 in GFI, 24 in GFI, 72 in TV) keep their own heights. Switches 44 in per the legend.
_EP = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "electrical_plan.json")))
_SNAP_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "electrical_snap.json")
_SNAP = json.load(open(_SNAP_P)) if os.path.exists(_SNAP_P) else {}   # tools/electrical/snap.mjs: ft to move each wall device onto the finished wall
_ROOMS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "house.json")))["meta"]["rooms"]
LOFT_FLOOR = next(r.get("floor") for r in _ROOMS if r["name"] == "Loft")
def _room(x, y, level):
    if level == "upper":
        a, b, c, d = LOFT
        return "Loft" if a <= x <= c and b <= y <= d else "Attic"
    if 0.5 <= x <= 12.12 and 28.241 < y <= 29.03:   # the utility room really ends at 28.241 (traced A-11); the strip south of it is the pantry and powder
        return "Pantry" if x < 5.6 else "Powder"
    if 30.25 <= x <= 31.12 and 10.7 <= y <= 15.03:   # bedroom 1's L, west of its main rectangle (A-11; door wall moved to x 30.25, the owner 11/19/2026)
        return "Bedroom 1"
    for r in _ROOMS:
        a, b, c, d = r["rect"]
        if not r.get("upper") and a <= x <= c and b <= y <= d and not r.get("outside"):
            return r["name"]
    return "Outside"
def _roof_under(y):
    return (_R["north_wall_height"] + y * _PN) if y <= YC2 else (_R["south_wall_height"] + (_HD - y) * _PS)
# Attic lights (owner, 12/22/2026: a couple of lights along the ceiling): two over the deck where the roof is high, one by the heat
# pump and ERV so they can be serviced. On the attic switch beside the loft's attic door. Positions ASSUMED.
for _k, (_x, _y, _what) in enumerate([(21.0, 20.4, "middle of the attic"), (33.5, 20.4, "east end, by the attic door"), (8.2, 27.3, "by the heat pump")]):
    light(f"attic_light_{_k + 1}", "Attic light", "Attic", "can_light", [7.9, 0.5], [_x, _y, round(_roof_under(_y) - 0.02, 3)], 0,
          "Plain LED shop or wafer fixture, 4000 K, about 2,000 lm (ASSUMED)", [["Light", "About 2,000 lm, 4000 K"], ["Where", f"Underside of the roof, {_what}"], ["Control", "Attic switch by the loft's attic door"]],
          ["Not on U-12. Added because the attic had a switch but no light (owner, 12/22/2026)."], slope=round(-_PN, 4), lumens=2000)
_SHEET = "The architect's sealed utility plans, 06/14/2026: "
_FIELD = "The sheet says outlet locations get confirmed with the owner in the field, so the electrician's rough in wins over this."
_FACE = {0: "north", 90: "east", 180: "south", 270: "west"}
_n = {}
def _eid(kind):
    _n[kind] = _n.get(kind, 0) + 1
    return f"elec_{kind}_{_n[kind]:02d}"
# The stick vacuum's charger outlet (PR 40) is not on U-11: it is added here so the Electrical layer has every outlet,
# and the vacuum builder only draws the charger plugged into it.
VAC_OY = VAC_Y - 7 / 12
_EP["devices"].append(dict(kind="outlet", x=VAC_WALL, y=round(VAC_OY, 3), z_in=18, facing=270, level="main", src="added #vacuum",
    note="Not on U-11. Added for the stick vacuum's charger in the hall closet, just north of its dock (owner, 11/19/2026: the vacuum moved here from the utility room)."))
_EP["devices"].append(dict(kind="outlet", x=round(RV_U + 4.5 / 12, 3), y=round(RV_BACK, 3), z_in=RV_OZ, facing=180, level="main", src="added #robot_vacuum",
    note="Not on U-11. Added for the robot vacuum's dock in the open bay under the coffee counter (owner, 12/21/2026), on the bay's back panel above the dock's top. The box mounts in the wall and the cabinet back is cut round it."))
_EP["devices"].append(dict(kind="outlet", x=31.07, y=32.55, z_in=16, facing=270, level="main", src="added #couch",
    note="Not on U-11. Added 12/22/2026 for the power recliners: this wall had no low outlet, only the one at 100 in. Behind the couch's south recliner, within 6 ft of the living room opening as wall outlet spacing asks. The north wall outlet by the corner (U-11 #62) moved about 5 in east so the two are within 12 ft along the wall."))
for _k, (_x, _y, _f, _nm) in enumerate(((17.1, 35.158, 180, "north wall, west of the barn doors"), (31.1, 35.158, 180, "north wall, east of the barn doors"),
                                        (17.063, 51.458, 0, "south wall, under the patio light switch"), (31.6, 51.458, 0, "south wall, east of the patio doors"))):
    _EP["devices"].append(dict(kind="outlet", x=_x, y=_y, z_in=16, facing=_f, level="main", src=f"added #dining_{_k + 1}",
        note=f"Not on U-11, which leaves the dining area without outlets. Added 12/22/2026 (owner): {_nm}. Clear of the barn doors' open leaves and the patio door trim. Spot ASSUMED."))
_EP["devices"].append(dict(kind="switch", gangs=2, x=17.1, y=35.158, z_in=44, facing=180, level="main", src="added #hall_doorway",
    note="Not on U-11. Added for the owner 12/28/2026: on your right as you come out of the front hall, between the doorway and the barn door, right above the outlet. The paddles talk to their lights by radio, so this box "
         "only needs power. If plain switches ever go in, the kitchen paddle needs a cable from the kitchen lights' breaker (G1)."))
_EP["devices"].append(dict(kind="switch", x=12.174, y=20.7, z_in=44, facing=90, level="main", src="added #bedroom_hall",
    note="Not on U-11. Added for the owner 12/28/2026: on the bedroom hall's west wall, about 1 1/2 ft from the pocket door to the front hall. A 3-way pair with the switch at the far end of this hall by the master bedroom."))
_EP["devices"].append(dict(kind="outlet", x=31.633, y=26.41, z_in=42, facing=90, level="main", gfi=True, src="added #vanity",
    note="Not on U-11. Added for the owner 12/28/2026: the second outlet over the vanity, 6 in south of the middle sconce to match the one 6 in north of it, so each side has its own."))
_EP["devices"].append(dict(kind="smoke", x=33.5, y=14.981, facing=0, level="main", src="added #master_smoke",
    note="Not on U-11, which has no alarm in the master bedroom: code asks for one in every bedroom. Added 1/1/2027 high on the closet side wall, so its cable comes from the attic and no roof panel is cut. Over 3 ft from the fan's blades and the return grille on this wall. Spot ASSUMED."))
_tagq = []
def _tag(n0=None, src=None):                    # every electrical item carries its sheet symbol, for the snap tool
    if _tagq:
        a, sr = _tagq.pop()
        for it_ in items[a:]:
            it_["src"] = sr
    if n0 is not None:
        _tagq.append((n0, src))
for dv in _EP["devices"]:
    if dv.get("left_out"):                      # on the sheet but not wanted: skipped, its number stays used so the others keep theirs
        _eid("outlet" if dv["kind"] == "special" else dv["kind"])
        continue
    _tag(len(items), dv["src"])
    k, x, y, lvl = dv["kind"], dv["x"], dv["y"], dv["level"]
    _s = _SNAP.get(dv["src"], 0.0)
    if _s and dv.get("facing") in (0, 90, 180, 270):
        _ux, _uy = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}[dv["facing"]]
        x, y = round(x + _ux * _s, 3), round(y + _uy * _s, 3)
    _f = dv.get("facing")                         # look up the room just in front of a wall device, not in the wall
    _dx, _dy = {0: (0, -0.4), 90: (0.4, 0), 180: (0, 0.4), 270: (-0.4, 0)}.get(_f, (0, 0)) if k != "floor_box" else (0, 0)
    room = "Outside" if dv.get("wp") else _room(x + _dx, y + _dy, lvl)
    floor = 0.0 if lvl == "main" else (LOFT_FLOOR if room == "Loft" else DECK)
    sheet = "U-11 main level" if lvl == "main" else "U-12 upper level"
    notes = ([dv["note"]] if dv.get("note") else []) + ([_SHEET + sheet + f" utility plan (symbol {dv['src'].split('#')[1]}).", _FIELD] if dv["src"].startswith("U-") else [])
    wall = f"{_FACE.get(dv.get('facing'), '')} facing".strip()
    if k == "smoke":
        c = ceiling_at(x, y)[0] if lvl == "main" else _roof_under(y)
        on_wall = _f is not None                  # most hang from the ceiling; on a wall the alarm's top edge sits 5 in below it (4 to 12 in allowed)
        where = f"High on the wall, {wall}" if on_wall else "Ceiling" if lvl == "main" or room == "Loft" else "Underside of the roof in the attic"
        items.append(dict(id=_eid("smoke"), name="Smoke alarm", category="Electrical", system="electrical.life_safety", room=room, layer="electrical",
            builder="smoke_alarm_wall" if on_wall else "smoke_alarm", size=[5.88, 2.32, 5.88], at=[x, y, round(c - (5 + 5.88 / 2) / 12 if on_wall else c, 3)], facing=_f or 0,
            info=dict(model="Kidde 20SA10-V hard wired smoke alarm, photoelectric, voice alerts, 10 year battery backup",
                specs=[["Where", where], ["Power", "120 V, 10 year battery backup, all wired together so they all sound"], ["Listing", "UL 217, 10th edition"], ["Replace", "10 years after installation"]],
                links=[["Home Depot product page", "https://www.homedepot.com/p/Kidde-Hardwired-Smoke-Detector-with-10-Year-Battery-Backup-Voice-Alerts-Interconnectable-and-LED-Warning-Lights-20SA10-V-21033154/331431432"]],
                notes=notes + ["Smoke only (owner, 1/1/2027): nothing in the house burns fuel and the garage is across the breezeway. U-11 calls for combination smoke and CO alarms, so the inspector has to agree.",
                               "Keep it 3 ft from supply registers, fan blades and the door of a bathroom with a tub or shower."])))
        continue
    z_in = dv["z_in"]
    if k == "floor_box":
        items.append(dict(id=_eid("floor"), name="Floor outlet", category="Electrical", system="electrical.power", room=room, layer="electrical",
            builder="floor_box", size=[4.6, 0.15, 4.6], at=[x, y, round(floor, 3)], facing=0,
            info=dict(model="Flush floor box with a brass cover, 120 V duplex", specs=[["Where", f"In the {room.lower()} floor"]], notes=notes)))
        continue
    if k in ("outlet", "special"):
        volts = dv.get("volts", 240 if k == "special" else 120)
        kind = "Special outlet" if k == "special" else ("Outdoor outlet" if dv.get("wp") else ("240 V outlet" if volts == 240 else "Outlet"))
        tags = (" GFI" if dv.get("gfi") and not dv.get("wp") else "") + (" by the TV" if z_in == 72 else "")
        model = ("Weatherproof GFCI receptacle with an in use cover" if dv.get("wp") else
                 "240 V receptacle" if volts == 240 and k != "special" else
                 "Dedicated circuit for the equipment, sized to its nameplate, disconnect if it needs one" if k == "special" else
                 "Duplex receptacle, GFCI" if dv.get("gfi") else "Duplex receptacle, 120 V, tamper resistant")
        items.append(dict(id=_eid("outlet"), name=f"{kind}{tags}, {z_in} in", category="Electrical", system="electrical.power", room=room, layer="electrical",
            builder="outlet", size=[2.75, 4.5, 0.3], at=[x, y, round(floor + (z_in - 2.25) / 12, 3)], facing=dv["facing"],
            gfi=bool(dv.get("gfi")), wp=bool(dv.get("wp")), volts=volts,
            info=dict(model=model, specs=[["Height", f"{z_in} in to the centre" + (" (U-11 legend)" if z_in == 16 else "")], ["On", f"The {wall} wall" if wall else "Wall"]],
                notes=notes)))
        continue
    if k == "switch":
        gangs = dv.get("gangs", 1)
        items.append(dict(id=_eid("switch"), name=f"{gangs} gang light switch, 44 in" if gangs > 1 else "Light switch, 44 in", category="Electrical", system="electrical.lighting", room=room, layer="electrical",
            builder="switch_plate", size=[2.75 + 1.81 * (gangs - 1), 4.5, 0.3], gangs=gangs, at=[x, y, round(floor + (44 - 2.25) / 12, 3)], facing=dv["facing"], smart=True,
            info=dict(model=(f"{gangs} gang plate of Inovelli Blue Series 2-1 Zigbee switches" if gangs > 1 else "Inovelli Blue Series 2-1 Zigbee switch (dimmer or on/off)"),
                price=PRICE_PRIVATE,
                links=[["Inovelli Blue Series 2-1", "https://inovelli.com/products/zigbee-matter-blue-series-smart-2-1-on-off-dimmer-switch"]],
                specs=[["Height", "44 in to the centre"], ["On", f"The {wall} wall"],
                       ["Mode", "Normal mode: it cuts real power to a plain light" if room in ("Pantry", "Utility", "Laundry", "Closet 1", "Garage", "Attic") else
                                "Smart bulb mode: keeps the lights powered and sends on, off and dim to them over Zigbee"]],
                notes=notes + [LIGHT_PLAN_NOTE, "Bindings are set once from the Zigbee2MQTT Bind tab and live in the switch and the lights, so the paddle still works with "
                               "Home Assistant or the coordinator off. Multi tap scenes and the warm evening shift need Home Assistant. A neutral in the box is wanted.",
                               "U-11 marks some of these 3-way or 4-way. A 3 way gets an Inovelli Aux switch or a second Blue bound to the first. Which ones switch which lights is on the sheet's dashed lines, not modelled here."])))
        continue
    if k in ("data", "tv_data"):
        items.append(dict(id=_eid("data"), name=("TV network outlet, 72 in" if k == "tv_data" else f"Network outlet, {z_in} in"), category="Low voltage",
            system="low_voltage", room=room, layer="lowvolt", builder="data_jack", size=[2.75, 4.5, 0.3], at=[x, y, round(floor + (z_in - 2.25) / 12, 3)], facing=dv["facing"],
            info=dict(model="Two port network outlet, CAT-6 (U-11 draws cable TV and CAT-5; CAT-6 costs about the same now)",
                specs=[["Height", f"{z_in} in to the centre"], ["Jacks", "Two network jacks, no coax"]],
                notes=notes + ["No coax anywhere in the house (owner, 11/19/2026): each U-11 cable TV and CAT-5 outlet becomes two network jacks, each with its own cable back to the network spot.", "Every network cable runs back to one spot. U-11 does not say where; the utility room or the mechanical platform by the electric panel are the usual choices."])))
        if k == "tv_data" and dv.get("mount", True):   # mount false: jack only, no TV mount (SE corner, the owner 11/21/2026)
            tv = dv.get("tv", False)
            tv_in = dv.get("tv_in", 70)                 # living room TV: 70 in (owner 11/21/2026), was a generic 65
            tv_w, tv_h = round(tv_in * 0.8716 + 0.7, 1), round(tv_in * 0.4903 + 1.2, 1)   # 16:9 panel plus a thin bezel
            ty = 30.65 if tv else y                    # the living room TV centres between its outlet and data jack
            items.append(dict(id=_eid("tv"), name=f"{tv_in} in TV on its wall mount" if tv else "TV mount", category="Low voltage", system="low_voltage", room=room, layer="lowvolt",
                builder="tv_mount", size=[24, 16, 1.6], tv=[tv_w, tv_h, 1.1] if tv else None, at=[x, ty, round(floor + 72 / 12 - 8 / 12, 3)], facing=dv["facing"],
                info=dict(model="Flat screen TV mount at 72 in, wall blocking behind it, 2 in sleeve down to a single gang box (U-11 legend)",
                    specs=[["Height", "72 in to the TV centre, confirm with the owner"], ["Blocking", "Needed in the wall before drywall"]],
                    notes=notes + ["The bracket is drawn generic: the TV and its mount are not picked yet. A recessed power and cable box behind the TV hides the cords."]
                        + ([f"The TV is a generic {tv_in} in set (about {tv_w:.0f} x {tv_h:.0f} in), the size the owner asked for 11/21/2026 (the architect's site plan furniture showed a 65). Its centre is at 72 in as U-11 draws it, which is high for watching from the couch; 42 to 48 in is more usual, so confirm before the blocking goes in."] if tv else []))))


# ERV boost controls (owner, 11/20/2026: add them to the model). One push button timer in each room the ERV exhausts, in its own
# low voltage box beside the room's light switch on the side away from the door, so the line voltage switch box stays as drawn.
# Each gets its own thin cable up the wall and across the attic to the ERV's boost terminals. Cable lengths are rough.
_ERV_AT = next(it_["at"] for it_ in items if it_["id"] == "erv")
for _sw_src, _room_n, _side, _bath in (("U-11 #24", "Bath 2", 1, "bath 2"), ("U-11 #27", "Powder", 1, "powder room"), ("U-11 #28", "Bath 1", 1, "bath 1")):
    _sw = next(it_ for it_ in items if it_.get("src") == _sw_src and it_.get("builder") == "switch_plate")
    _f = _sw["facing"]
    _ax = (1, 0) if _f in (0, 180) else (0, 1)           # along the wall
    _off = (_sw["size"][0] / 2 + 1.0 + 2.75 / 2) / 12 * _side
    _bx, _by = round(_sw["at"][0] + _ax[0] * _off, 3), round(_sw["at"][1] + _ax[1] * _off, 3)
    _len = abs(_bx - _ERV_AT[0]) + abs(_by - _ERV_AT[1]) + (CEIL - 44 / 12) + (_ERV_AT[2] - CEIL) + 6
    items.append(dict(id=f"erv_boost_{_room_n.lower().replace(' ', '')}", name="ERV boost timer, 44 in", category="Electrical", system="hvac.ventilation", room=_room_n, layer="electrical",
        builder="boost_timer", size=[2.75, 4.5, 0.3], at=[_bx, _by, _sw["at"][2]], facing=_f, src="added #erv_boost",
        info=dict(model="Broan VBATHW 20/40/60 minute push button control for the ERV", price=PRICE_PRIVATE,
            specs=[["Does", "One press runs the ERV on high for 20 minutes, two for 40, three for 60, then it drops back to its continuous low. The lights show which"],
                   ["Height", "44 in to the centre, beside the light switch"],
                   ["Wiring", f"Its own low voltage cable to the ERV's boost terminals in the attic, about {round(_len / 5) * 5} ft: up this wall into the attic and across the deck to the unit. Thin thermostat style cable, no line voltage"],
                   ["Box", "A low voltage mounting ring (no box), about 1 in from the light switch plate"]],
            notes=[f"Added for the {_bath} (owner, 11/20/2026): the ERV does all the bathroom exhaust, so this is the bathroom's fan button. Not on U-11.",
                   "Every control's cable goes back to the ERV on its own; check Broan's wiring diagram for how many controls its boost terminals take and which cable it calls for. "
                   "The electrician pulls these at rough in, with the walls open.",
                   "Boost pulls harder from every bathroom grille at once. The litter box branch stays at 20 CFM on its flow limiter."],
            placement=f"{_room_n}, beside the light switch by the door.")))

# ------------------------------------------------------------------ site: planted trees, transformer, gravel drive
# Positions from [site_plantings] (traced from the 10/29/2026 drone photo). Each stands on the web terrain: heights come
# from model/data/terrain/web_ground.json, sampled off site.glb by tools/ground_grid.mjs.
SP = CFG.get("site_plantings")
if SP:
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from grade import ground                     # web_ground.json plus the 11/22/2026 regrade near the buildings (model/grade.py)
    PHOTO = "Traced from the owner's drone photo of 10/29/2026 (DJI_0218), lined up on the four slab corners, so the spot is good to about a foot."
    def tree(id, name, kind, xy, h_ft, model, notes, seed):
        x, y = xy
        items.append(dict(id=id, name=name, category="Planted tree" if kind != "taxus" else "Planted shrub", system="site.plantings", room="Yard",
            layer="plantings", builder="conifer", kind=kind, seed=seed, size=[round(h_ft * 12 * (0.62 if kind == "spruce" else 0.7 if kind == "pine" else 1.25), 1), round(h_ft * 12, 1), 0],
            at=[round(x, 2), round(y, 2), round(ground(x, y), 3)], facing=(seed * 47) % 360,
            info=dict(model=model, specs=[["Height now", f"About {h_ft:g} ft, ASSUMED from the photo"]],
                      notes=notes + [PHOTO], placement=f"{round(x)} ft east and {round(-y)} ft north of the slab's NW corner.")))
    SPRUCE = "Norway spruce (Picea abies)"
    SPRUCE_NOTES = ["Grows about 1 to 2 ft a year once settled, to 40 to 60 ft tall and 25 to 30 ft wide. Drawn at planting size."]
    tree("tree_white_pine", "White pine", "pine", SP["white_pine"], SP["pine_height_ft"], "Eastern white pine (Pinus strobus)",
         ["West end of the line of five north of the house (owner, 11/19/2026).", "Grows fast, to 50 to 80 ft tall and 20 to 40 ft wide. Drawn at planting size.",
          "Found in the photo by its long morning shadow, about 70 ft west of the first spruce, as the owner described."], 1)
    for k, xy in enumerate(SP["north_spruces"]):
        tree(f"tree_spruce_n{k + 1}", f"Norway spruce {k + 1} of the north row", "spruce", xy, SP["spruce_height_ft"], SPRUCE,
             ["One of four Norway spruces east of the white pine in the line north of the house (owner, 11/19/2026)."] + SPRUCE_NOTES, 2 + k)
    for k, xy in enumerate(SP["east_spruces"]):
        tree(f"tree_spruce_e{k + 1}", f"Norway spruce {k + 1} by the woods", "spruce", xy, SP["spruce_height_ft"] * 1.1, SPRUCE,
             ["One of two Norway spruces east of the drive, by the woods (owner, 11/19/2026)."] + SPRUCE_NOTES, 7 + k)
    for k, xy in enumerate(SP["taxus"]):
        tree(f"taxus_{k + 1}", f"Taxus {k + 1} of 7", "taxus", xy, SP["taxus_height_ft"], "Taxus (also sold as yew), variety not known",
             ["Seven taxus in a line along the woods edge, north to south (owner, 11/19/2026).",
              "Every part of a taxus but the red flesh of the berry is poisonous to people, dogs and horses. Keep clippings away from animals."], 11 + k)
    tx, ty = SP["transformer"]
    items.append(dict(id="pad_transformer", name="Pad mounted transformer", category="Electric service", system="electrical.service", room="Yard",
        layer="site", builder="pad_transformer", size=[38, 34, 42], at=[tx, ty, round(ground(tx, ty), 3)], facing=SP.get("transformer_facing", 270),
        info=dict(model="Single phase pad mounted utility transformer, green, on a pad. Owned by the utility",
          specs=[["Size drawn", "About 38 W x 42 D x 34 H in on a 48 x 52 in pad, typical of 25 to 50 kVA units. ASSUMED"],
                 ["Clearances", "Utilities usually want about 10 ft clear in front of the doors and 3 ft at the sides and back. Check with the utility before planting closer."]],
          notes=["The green box at the south end of the taxus line (owner, 11/19/2026). It feeds the house service underground.", PHOTO],
          placement=f"{round(tx)} ft east and {round(ty)} ft south of the slab's NW corner, doors toward the drive (ASSUMED).")))
    # gravel drive: a smooth centreline, cross sections every 2 ft laid on the ground with a shallow crown and shoulders
    cl = SP["drive_centerline"]; W = SP["drive_width_ft"]
    def cr(p0, p1, p2, p3, t):
        return tuple(0.5 * (2 * p1[i] + (-p0[i] + p2[i]) * t + (2 * p0[i] - 5 * p1[i] + 4 * p2[i] - p3[i]) * t * t + (-p0[i] + 3 * p1[i] - 3 * p2[i] + p3[i]) * t ** 3) for i in (0, 1))
    P = [cl[0]] + cl + [cl[-1]]
    dense = []
    for k in range(1, len(P) - 2):
        seg = ((P[k + 1][0] - P[k][0]) ** 2 + (P[k + 1][1] - P[k][1]) ** 2) ** 0.5
        n = max(1, int(seg / 1.0))
        dense += [cr(P[k - 1], P[k], P[k + 1], P[k + 2], t / n) for t in range(n)]
    dense.append(tuple(cl[-1]))
    st, acc, last = [dense[0]], 0.0, dense[0]           # resample about every 2 ft
    for q in dense[1:]:
        acc += ((q[0] - last[0]) ** 2 + (q[1] - last[1]) ** 2) ** 0.5; last = q
        if acc >= 2.0: st.append(q); acc = 0.0
    if st[-1] != dense[-1]: st.append(dense[-1])
    OFF = [(-W / 2 - 0.7, -0.06), (-W / 2, 0.12), (-W / 4, 0.14), (0, 0.15), (W / 4, 0.14), (W / 2, 0.12), (W / 2 + 0.7, -0.06)]   # (across ft, height above ground ft)
    rows, length = [], 0.0
    for k, (x, y) in enumerate(st):
        a, b = st[max(0, k - 1)], st[min(len(st) - 1, k + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]; L = (dx * dx + dy * dy) ** 0.5 or 1
        nx, ny = -dy / L, dx / L
        if k: length += ((x - st[k - 1][0]) ** 2 + (y - st[k - 1][1]) ** 2) ** 0.5
        rows.append([[round(x + nx * o, 2), round(y + ny * o, 2), round(ground(x + nx * o, y + ny * o) + h, 3)] for o, h in OFF])
    x0, y0, x1, y1 = SP["old_drive_cull"]
    items.append(dict(id="gravel_drive", name="Gravel drive", category="Site", system="site.drive", room="Yard", layer="site",
        builder="drive", size=[W * 12, 2, round(length * 12)], at=[0, 0, 0], facing=180, rows=rows,
        cull=[dict(box=[x0, y0, -30, x1, y1, 30], materials=["Gravel"])],
        info=dict(model="Gravel drive as built",
          specs=[["Width", f"About {W:g} ft"], ["Length", f"About {round(length / 10) * 10:.0f} ft from the road to the garage pad"],
                 ["Shape", "Straight south from the road, parallel to the woods, then a J loop round south of the garage and back north into the garage pad"]],
          notes=[PHOTO + " North of the photo it is drawn straight on to the road on the same heading.",
                 "It sits about 40 ft further west than the first model guessed, which put it 10 ft off the tree line."])))

_tag()
trusses = dict(id="floor_trusses", name="Open web floor trusses", category="Structure", system="structure.floor", regions=FLAT, loft_regions=[LOFT],
    z0=CEIL, depth_in=TRUSS_IN, spacing_in=CFG["floor_trusses"]["spacing_in"], deck_in=DECK_IN, grid_x0=TG, xs=[truss_xs(r) for r in FLAT + [LOFT]], solid_ends=TENDS, chord_w_in=CFG["floor_trusses"].get("chord_w_in", 3.5), web_in=CFG["floor_trusses"].get("web_in", 1.5), web_pitch_in=CFG["floor_trusses"].get("web_pitch_in"), web_y0=TWEB0, web_y0_region=[_reg_web0(truss_xs(r), r) for r in FLAT + [LOFT]], max_cross_in=CFG["floor_trusses"]["max_round_duct_in"],
    info=dict(model="11-7/8 in open web floor trusses",
      specs=[["Depth", "11-7/8 in (owner, 11/16/2026)"], ["Chords", "2.5 in wide, webs 1.5 x 1.5 in (owner, 11/20/2026)"], ["Web openings", "Triangles 19.5 in along the chord, 13 in legs, 8.5 in high inside: a 7 in round duct passes (owner, 11/20/2026)"], ["Floor top", f"{DECK:.2f} ft above the slab with 3/4 in decking"],
             ["Spacing", "16 in on centre from the west wall, doubled at the east wall (owner, 11/20/2026)"], ["Span", "North to south, continuous over the interior walls"], ["Ends", "Solid trimmable ends at the bearing walls, open webs between (owner's photo, 11/20/2026)"]],
      notes=["The attic deck and the loft floor sit on these, about 3 in higher in the attic and 2 in higher in the loft than the sealed plans.",
             "The loft railing, pony wall, ladder and furniture come from the last Blender export and still sit at the old height, about 2 in low, until the next export."]))

# ------------------------------------------------------------------ threading the truss webs
# The owner, 11/27/2026: the trusses are measured, so the ducts follow them. A round duct crossing the trusses has to pass
# through one row of web triangles, and the webs are laid out as site/equipment.js draws them (measured 21 in triangles,
# lined up truss to truss from web_y0). Each straight east-west run that crosses trusses is moved, within 9 in north or
# south and up or down between the chords, to where it clears every chord and web it passes by the most; a grille at its
# end moves with it. tools/truss_clash.py checks the same geometry.
def _truss_planes(t):
    D_, CH_, WW_ = t["depth_in"] / 12, 1.5 / 12, t["web_in"] / 12
    P_ = (t["web_pitch_in"] or 0) / 24
    lo_, hi_ = t["z0"] + 0.07 + CH_, t["z0"] + D_ - 0.01 - CH_
    out = []
    for ri, (rx0, ry0, rx1, ry1) in enumerate(t["regions"] + t["loft_regions"]):
        y0_, y1_ = ry0 + 0.05, ry1 - 0.05
        for x in t["xs"][ri]:
            w0, w1, sol = y0_, y1_, []
            for ex, ey0, ey1 in t["solid_ends"]:
                if abs(ex - x) > 0.01 or ey1 <= y0_ or ey0 >= y1_:
                    continue
                atN, atS = ey0 <= y0_ + 0.2, ey1 >= y1_ - 0.2
                if not (atN or atS):
                    continue
                e0, e1 = (y0_, min(ey1, y1_)) if atN else (max(ey0, y0_), y1_)
                sol.append((e0, e1))
                if atN: w0 = max(w0, e1)
                else: w1 = min(w1, e0)
            o = [w for w in t["web_y0"] if abs(w[0] - x) < 0.01 and w[2] < ry1]
            if not o and t["web_y0_region"][ri] is not None:
                o = [[x, t["web_y0_region"][ri]]]
            nodes = []
            if o and P_:
                k = math.ceil((w0 - o[0][1]) / P_ - 1e-6)
                while o[0][1] + k * P_ <= w1 + 1e-6:
                    nodes.append((o[0][1] + k * P_, hi_ if k % 2 == 0 else lo_)); k += 1
            else:
                n_ = max(2, round((w1 - w0) / (P_ or D_ * 1.5)))
                nodes = [(w0 + k * (w1 - w0) / n_, hi_ if k % 2 else lo_) for k in range(n_ + 1)]
            out.append(dict(x=x, y0=y0_, y1=y1_, solids=sol, segs=list(zip(nodes, nodes[1:])) if w1 - w0 > 0.3 else []))
    return out, lo_, hi_, WW_
def truss_clearance(planes, lo_, hi_, ww, y, z, r):
    """least clearance (ft) of a round duct radius r at (y, z) across the given truss planes; negative = it hits"""
    c = min(z - r - lo_, hi_ - z - r)
    for p_ in planes:
        for e0, e1 in p_["solids"]:
            if e0 - r < y < e1 + r: c = min(c, -1.0)
        for (ya, za), (yb, zb_) in p_["segs"]:
            dy_, dz_ = yb - ya, zb_ - za
            u = max(0.0, min(1.0, ((y - ya) * dy_ + (z - za) * dz_) / (dy_ * dy_ + dz_ * dz_)))
            c = min(c, math.hypot(y - ya - u * dy_, z - za - u * dz_) - ww / 2 - r)
    return c
def _segdist(p1, q1, p2, q2):                       # closest distance between two 3D segments (sampled finely enough here)
    best = 1e9
    for i in range(21):
        t = i / 20
        p = [p1[k] + (q1[k] - p1[k]) * t for k in range(3)]
        d_ = [q2[k] - p2[k] for k in range(3)]; L2 = sum(v * v for v in d_) or 1e-9
        u = max(0.0, min(1.0, sum((p[k] - p2[k]) * d_[k] for k in range(3)) / L2))
        best = min(best, math.dist(p, [p2[k] + d_[k] * u for k in range(3)]))
    return best
def _thread_ducts():
    """Move each straight east-west round run in the truss space sideways (and up or down) until it passes through the same web
    opening in every truss it crosses. Bent runs move their corner points and are bent again, so the arcs follow."""
    planes, lo_, hi_, ww = _truss_planes(trusses)
    def rad(o):
        sz = o["size"]
        return sz / 24 if isinstance(sz, (int, float)) else min(sz) / 24   # a flat rect duct: its height (pipe_clash.py checks the real boxes)
    def legs(o):
        return getattr(o["points"], "raw", o["points"])
    def crossing(P, i):                               # a straight east-west leg in the truss space
        a, b = P[i], P[i + 1]
        return abs(a[1] - b[1]) < 1e-3 and abs(a[2] - b[2]) < 1e-3 and abs(a[0] - b[0]) >= 0.3 and lo_ < a[2] < hi_
    pending = set()                                   # legs still to be threaded do not block yet: they move after
    byid = {d["id"]: d for d in ducts}
    for o in ducts:
        if isinstance(o["size"], (int, float)):
            L = legs(o)
            for i in range(len(L) - 1):
                if crossing(L, i): pending.add((o["id"], i))
    def is_pending(o, p, q):                          # this drawn segment lies on a leg still to be threaded
        for oid, j in pending:
            if oid != o["id"]:
                continue
            a, b = legs(o)[j][:3], legs(o)[j + 1][:3]
            xl, xh = sorted((a[0], b[0]))
            if all(abs(t[1] - a[1]) < 1e-3 and abs(t[2] - a[2]) < 1e-3 and xl - 1e-3 <= t[0] <= xh + 1e-3 for t in (p, q)):
                return True
        return False
    def others_ok(d, xa, xb, y, z, r_):              # stays 1/4 in off every other duct it is not joined to
        for o in ducts:
            if o is d or o.get("parent") == d["id"] or d.get("parent") == o["id"]:
                continue
            for p, q in zip(o["points"], o["points"][1:]):
                if max(p[0], q[0]) < min(xa, xb) - 1 or min(p[0], q[0]) > max(xa, xb) + 1 or abs((p[1] + q[1]) / 2 - y) > 3 + abs(p[1] - q[1]):
                    continue
                if is_pending(o, p, q):
                    continue
                if _segdist([xa, y, z], [xb, y, z], p, q) < r_ + rad(o) + 0.25 / 12:
                    return False
        return True
    def across(a, b, r_):
        xl, xh = sorted((a[0], b[0]))
        return [p_ for p_ in planes if xl - r_ < p_["x"] < xh + r_ and p_["y0"] <= a[1] <= p_["y1"]]
    def options(d, i):                                # how many spots near it clear the trusses alone: the tightest legs go first
        a, b = legs(d)[i], legs(d)[i + 1]; r_ = d["size"] / 24; cr = across(a, b, r_)
        return sum(1 for j in range(-75, 76, 5) if all(p_["y0"] <= a[1] + j / 100 <= p_["y1"] for p_ in cr)
                   and any(truss_clearance(cr, lo_, hi_, ww, a[1] + j / 100, lo_ + r_ + (hi_ - lo_ - 2 * r_) * k / 20, r_) >= 0 for k in range(21)))
    for did, i in sorted(pending, key=lambda q: (options(byid[q[0]], q[1]), q)):
        d = byid[did]
        r_, L = d["size"] / 24, legs(d)
        a, b = L[i], L[i + 1]
        pending.discard((did, i))
        cr = across(a, b, r_)
        if not cr or truss_clearance(cr, lo_, hi_, ww, a[1], a[2], r_) >= 0.25 / 12:
            continue
        best = None
        for j in range(-75, 76):
            y = a[1] + j / 100
            if any(not (p_["y0"] <= y <= p_["y1"]) for p_ in cr):
                continue
            for k in range(0, 41):
                z = lo_ + r_ + (hi_ - lo_ - 2 * r_) * k / 40
                c = truss_clearance(cr, lo_, hi_, ww, y, z, r_)
                key = (min(c, 0.25 / 12), -abs(j), c)          # clear by 1/4 in if it can, then the smallest move
                if c < 0 or (best is not None and key <= best[0]) or not others_ok(d, a[0], b[0], y, z, r_):
                    continue
                best = (key, y, z, c)
        if best is None:
            print(f"!! {did}: no opening near y {a[1]:.2f} lines up through all {len(cr)} trusses")
            continue
        _, y, z, c = best
        oy, oz = a[1], a[2]
        for g in d.get("grilles", []):
            if not g.get("wall") and abs(g["at"][1] - oy) < 1e-3 and any(abs(g["at"][0] - q[0]) < 1e-3 for q in (a, b)):
                g["at"][1] = round(y, 3)
        L[i] = [a[0], round(y, 3), round(z, 3)]; L[i + 1] = [b[0], round(y, 3), round(z, 3)]
        if L is not d["points"]:
            d["points"] = bend(L, d["points"].r)
        d.setdefault("threaded", []).append([round(oy, 3), round(y, 3), round(oz, 3), round(z, 3), round(c * 12, 2)])
_thread_ducts()

# Wall grilles were placed against the A-11 faces of the partitions. make_house.py builds the walls A-11 draws as a bare
# 3 1/2 in stud a 2x4 plus 5/8 in drywall each side thick (owner 11/21/2026), so those faces moved about 5/8 in into the
# rooms (house.json meta.partitions). Move each wall grille on such a face out with it, keeping its offset from the face.
def _follow_drywall():
    parts = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "house.json")))["meta"].get("partitions", [])
    for d in ducts:
        for gr in d.get("grilles", []):
            if not gr.get("wall"):
                continue
            x, y = gr["at"][0], gr["at"][1]
            for p_ in parts:
                a, b = p_["a11"], p_["built"]
                alongx = a[1] - a[0] >= a[3] - a[2]
                u, v, k = (x, y, 2) if alongx else (y, x, 0)          # u along the wall, v across it, k: index of the low face
                lo, hi = (a[0], a[1]) if alongx else (a[2], a[3])
                if not (lo - 0.01 <= u <= hi + 0.01):
                    continue
                for old, new in ((a[k], b[k]), (a[k + 1], b[k + 1])):
                    if old != new and abs(v - old) < 0.1 and (v - old) * (new - old) > -0.1 * abs(new - old):
                        v2 = round(v + (new - old), 4)
                        gr["at"] = [v2, y] + gr["at"][2:] if not alongx else [x, v2] + gr["at"][2:]
                        break
                else:
                    continue
                break


# ------------------------------------------------------------------ return stacks through the truss bearing plates
# The owner, 11/24/2026: the attic floor trusses bear on the top plate of the hall 2 north wall (bedrooms 2 and 3 and the study)
# and of bedroom 1's south wall, so every low return stack in those walls goes through a bearing plate. He chose (11/24/2026,
# over a ceiling or high return and over transfer grilles to hall 2) to keep the low grilles and strap the plates: each stack
# is narrowed to the part of its stud bay that sits between two trusses (about 12 in, so no truss bears over the cut), and a
# 16 ga x 1 1/2 in strap runs across the cut on the face of each top plate, 6 in past it each side with eight 10d nails each
# side (IRC R602.6.1: more than half the plate's width removed in a bearing wall).
# 11/27/2026 (owner): bath 2's 10 in supply stack goes up through the same hall 2 wall plates, so it gets the same straps,
# and make_house.py now cuts every top plate where a stack passes.
STRAP_NOTE = ("Top plate straps (owner, 11/24/2026): the attic trusses bear on the top plate of this wall, so each stack sits between two trusses (the "
              "returns are narrowed to about 12 in for it), and a 16 ga x 1 1/2 in galvanized strap crosses the cut on each of the two top plates, 6 in past it each side "
              "with eight 10d nails each side (IRC R602.6.1). Framer and truss supplier to confirm.")
def _strap_return_stacks():
    D = {d["id"]: d for d in ducts}
    xs_all = sorted(set(round(v, 4) for xs_ in trusses["xs"] for v in xs_))
    CWH = CFG["floor_trusses"].get("chord_w_in", 3.5) / 24
    for sid in ["return_bed3_stack", "return_bed3_stack2", "s_bed2_stack"] + (["s_study_stack"] if PC_ATTIC else ["return_study_stack", "return_study_stack2"]) + ["s_bed1_stack", "s_bed1b_stack", "s_bath2_stack"]:
        d = D[sid]; x = d["points"][0][0]; y = d["points"][0][1]; w = d["size"][0] / 12
        a, b = x - w / 2, x + w / 2
        for tx in xs_all:                          # pull each end of the cut 1/4 in clear of any truss chord over it
            if tx - CWH - 0.25 / 12 < a < tx + CWH + 0.25 / 12: a = tx + CWH + 0.25 / 12
            if tx - CWH - 0.25 / 12 < b < tx + CWH + 0.25 / 12: b = tx - CWH - 0.25 / 12
        x2 = round((a + b) / 2, 3); w2 = round((b - a) * 12, 2)
        d["size"] = [w2, 2.5]; d["points"] = [[x2, p[1], p[2]] for p in d["points"]]
        for g in ducts:                            # the low grille follows its stack
            for gr in g.get("grilles", []):
                if abs(gr["at"][0] - x) < 0.02 and abs(gr["at"][2] - LOW) < 0.05 and abs(gr["at"][1] - y) < 0.5: gr["at"][0] = x2
        L = round(w2 + 12)
        hall = abs(y - 10.8) < 0.1
        if not hall and any(abs(ln["at"] - 15.262) < 0.1 for ln in CFG.get("framing", {}).get("two_by_six", [])):
            continue                               # wall C is 2x6 (owner 11/30/2026): a 2 1/2 in cut is under half its 5 1/2 in plate, no strap needed
        face = 10.8 + 1.75 / 12 + 0.01 if hall else 15.26 - 1.75 / 12 - 0.01   # the hall 2 face, or the closet 1 face
        for k, z in enumerate([CEIL - 1.5 / 12, CEIL - 3.0 / 12]):
            items.append(dict(id=f"plate_strap_{sid}_{k}", name="Top plate strap", category="Framing", system="framing", layer="ducts", builder="plate_strap",
                              size=[L, 1.5, 0.06], at=[x2, face, z], facing=180 if hall else 0,
                              info=dict(model=f"16 ga x 1-1/2 x {L} in galvanized strap, eight 10d nails each side",
                                        notes=[f"The {w2} in {'supply' if sid.startswith('s_') else 'return'} stack cuts about 70% of the plate's 3 1/2 in width where the attic trusses bear, so IRC R602.6.1 asks for "
                                               "a 16 ga strap 1 1/2 in wide across the cut, at least 6 in past it each side, with eight 10d nails each side. One on the upper "
                                               "plate and one on the lower. " + ("The stack already sits between the two trusses over it." if sid.startswith("s_") else "The stack is narrowed from 14 in so it stays between the two trusses over it.")
                                               + ("" if hall else " If this wall turns out to be a 2x6, the cut is under half the plate and the straps are not required.")])))
    for rid in ("return_bed23", "s_bed2", "s_study" if PC_ATTIC else "return_study", "s_bed1", "s_bed1b", "s_bath2"):
        D[rid]["info"]["notes"].append(STRAP_NOTE)
_strap_return_stacks()

_follow_drywall()

# ------------------------------------------------------------------ Starlink dish on a post in the west yard (PLANNED, owner 12/22/2026)
SL = CFG.get("starlink", {})
if SL.get("enabled"):
    from grade import ground
    (SLX, SLY), (SLE_Y, SLE_Z), (SLP_X, SLP_Z) = SL["post"], SL["entry"], SL["psu"]
    _gz, _gw, _bury = ground(SLX, SLY), ground(-0.6, SLE_Y), SL["bury_in"] / 12
    _n = 12                                                                    # the trench follows the ground
    _trench = [[SLX + (-0.35 - SLX) * k / _n, SLY + (SLE_Y - SLY) * k / _n] for k in range(_n + 1)]
    _trench = [[x, y, (ground(x, y) if k < _n else _gw) - _bury] for k, (x, y) in enumerate(_trench)]
    SL_BURIED = [[SLX, SLY, _gz + SL["post_height_in"] / 12 - 0.1]] + _trench + [[-0.35, SLE_Y, SLE_Z]]
    SL_INSIDE = [[-0.35, SLE_Y, SLE_Z], [0.27, SLE_Y, SLE_Z], [0.27, SLE_Y, 9.25], [1.32, SLE_Y, 9.25], [1.32, UN - 0.28, 9.25], [1.32, UN - 0.28, 8.62],     # up a chase in the west wall, over the ceiling in the first truss bay,
                 [SLP_X, UN - 0.28, 8.62], [SLP_X, UN - 0.28, SLP_Z + 0.4], [SLP_X, UN + 0.03, SLP_Z + 0.4]]                                      # then through the north wall's studs (under the ducts) to the power supply
    _len = lambda q: sum(math.dist(u, v) for u, v in zip(q, q[1:]))
    SL_LEN = _len(SL_BURIED) + _len(SL_INSIDE) + 10
    _bits = "Trench about %d ft" % round(_len(_trench))
    items.append(dict(id="starlink_dish", name="Starlink dish on a post", category="Network", system="lowvolt.network", room="Yard", layer="mechanical",
        builder="starlink", size=SL["size_in"], at=[SLX, SLY, round(_gz, 3)], facing=0, tilt=SL["tilt_deg"], post=[SL["post_height_in"], SL["post_dia_in"]],
        info=dict(model="Starlink Standard 4 (PLANNED, only if Starlink wins over the cellular service)",
            specs=[["Size", "23.4 x 15.1 x 1.6 in, 6.4 lb. The smaller V5 (15.1 x 12 x 1.3 in, 2.4 lb) fits the same post"],
                   ["Aim", f"North, tilted about {SL['tilt_deg']:g} degrees; the Starlink app sets the exact aim"], ["View", "110 degree cone"],
                   ["Post", f"1-1/2 in steel pipe, {SL['post_height_in'] / 12:g} ft above ground, in a concrete footing below frost (about 3 ft)"],
                   ["Line", f"{_bits} at {SL['bury_in']:g} in deep, conduit all the way. About {SL_LEN:.0f} ft of cable from dish to power supply, slack included; Starlink sells a 45 m (147 ft) one"]],
            notes=["PLANNED (owner, 12/22/2026: a post in the yard to the west with a buried line, instead of on the house). The exact spot and height are ASSUMED.",
                   "The buried line is Starlink's own cable, which carries the dish's power. It is not made to be buried bare, so it goes in conduit big enough to pull its plugs through, with a pull string.",
                   "A spare outdoor rated Cat6 goes in the same conduit (owner, 12/22/2026), for a cellular receiver on the same post.",
                   "The conduit leaves room beside the geothermal trench (which leaves the house a few feet further north) and never crosses it. The traced loops and septic laterals are from drone photos, so have the lines marked before digging.",
                   "An outdoor metal post and its cable need grounding and surge protection where the line enters the house. Ask the electrician.",
                   "Scan the sky from the real spot with the Starlink app before digging: the trees in this model come from lidar and may have grown."],
            links=[["Standard 4 spec sheet", "https://www.speedcast.com/wp-content/uploads/2026/05/Speedcast-specification_sheet_standard4-minirouter-May2026.pdf"],
                   ["V5 spec sheet", "https://starlink.com/public-files/specification_sheet_starlink_V5.pdf"]],
            placement=f"West yard, about {round(-SLX)} ft west of the house and {round(SLY - 52)} ft south of its southwest corner.")))
    items.append(dict(id="starlink_psu", name="Starlink power supply", category="Network", system="lowvolt.network", room="Utility", layer="mechanical",
        builder="generic", size=[3.9, 7.6, 1.4], at=[SLP_X, UN, SLP_Z], facing=180,
        info=dict(model="Starlink power supply (PLANNED)", specs=[["Size", "7.6 x 3.9 x 1.4 in"], ["Power", "120 V, from the utility room's north wall outlet"], ["Out", "Ethernet to the router in the attic rack"]],
            notes=["PLANNED, only if Starlink wins over the cellular service. Spot ASSUMED.", "In the utility room so the dish's cable reaches wherever the rack stands."],
            placement="Utility room north wall, above the litter box.")))
    runs.append(dict(id="starlink_riser", info_of="starlink_dish", dia=1.9, mat="condensate",                     # conduit up the wall, where the line comes in
        points=[[-0.35, SLE_Y, round(_gw - 0.3, 3)], [-0.35, SLE_Y, SLE_Z], [-0.08, SLE_Y, SLE_Z]]))
    STARLINK = dict(buried=SL_BURIED, inside=SL_INSIDE, length_ft=round(SL_LEN))
else:
    STARLINK = None

# ------------------------------------------------------------------ boxes for lights drawn elsewhere, and the garage switch (12/22/2026)
# The pendants' boxes, and the boxes of the barn style wall lights that come with the shell: these put the lights on a circuit and
# give each a cable.
_PEND_SW = {"Kitchen": "With the kitchen lights, the 2 gang plate by the west door (U-11)", "Entry": "With the great room ceiling lights (U-11)"}
for _p in PENDANT["items"]:
    _cz, _cs = ceiling_at(_p["x"], _p["y"])
    items.append(dict(id=f"light_box_pendant_{_p['id']}", name=f"{_p['name']}: ceiling box", category="Electrical", system="electrical.lighting", room=_p["room"], layer="electrical",
        builder="light_box", size=[4.0, 1.5], at=[_p["x"], _p["y"], round(_cz, 3)], facing=0, slope=round(_cs, 4),
        info=dict(model="Round ceiling box for a pendant", specs=[["Feeds", _p["name"]], ["Switch", _PEND_SW[_p["room"]]]],
                  notes=["Three over the island, as U-11 draws them (owner, 1/1/2027)."] if _p["room"] == "Kitchen" else [])))
_WALLN = {"W": ("west door", lambda u: (0.0, u), 270, "One of the two switches in the 2 gang plate by the west door (U-11)"),
          "S": ("patio", lambda u: (u, _HD), 180, "The switch at the west end of the patio doors (U-11)")}
for _k, _fx in enumerate(q for q in CFG["furnishings"]["exterior_fixtures"] if q["type"] == "light"):
    _nm, _at, _f, _sw = _WALLN[_fx["wall"]]
    items.append(dict(id=f"light_box_outside_{_k + 1}", name=f"Outside wall light box, {_nm}", category="Electrical", system="electrical.lighting", room="Outside", layer="electrical",
        builder="light_box", size=[4.0, 1.5], at=[round(q_, 3) for q_ in _at(_fx["u"])] + [_fx["z"]], facing=_f, wall=True,
        info=dict(model="Round weatherproof wall box for the light", specs=[["Height", f"{_fx['z']:g} ft"], ["Switch", _sw]],
                  notes=["U-11 note 28 wants the outside lights behind a photocell on the north side; a smart switch's sunset schedule can do the same job, so settle which with the electrician."])))
for _id, _nm, _at, _f, _where in (
        ("garage_switch", "by the breezeway door", [63.73, 42.58], 90, "On the corner post, on the latch side of the door to the breezeway"),
        ("garage_switch_2", "by the overhead doors", [80.3, 42.35], 0, "Between the two overhead doors, on the post east of the car charger")):
    items.append(dict(id=_id, name=f"Garage light switch, {_nm}", category="Electrical", system="electrical.lighting", room="Garage", layer="electrical",
        builder="switch_plate", size=[2.75, 4.5, 0.3], gangs=1, surface=True, at=_at + [round(G_FLOOR + (44 - 2.25) / 12, 3)], facing=_f,
        info=dict(model="Three way switch in a surface box (PLANNED, spot ASSUMED)", specs=[["Height", "44 in to the centre"], ["Lights", "The four garage lights, from either switch"], ["Where", _where]],
            notes=["Not on U-11, which leaves the garage to a separate design. Code wants a wall switch for the garage lights.",
                   "Two switches (owner, 12/22/2026): one by the breezeway door, one by the overhead doors, with 14/3 cable between them."])))
# Garage outlets (owner, 12/22/2026; not on U-11): surface boxes on the pole barn's posts, plus one over each bay for a door opener.
_GOZ = round(G_FLOOR + (48 - 2.25) / 12, 3)
for _id, _nm, _at, _f in (("garage_outlet_w", "west wall", [63.73, 29.0], 90), ("garage_outlet_n1", "north wall, west", [71.29, 15.65], 180),
                          ("garage_outlet_n2", "north wall, middle", [79.08, 15.65], 180), ("garage_outlet_n3", "north wall, east", [86.88, 15.65], 180),
                          ("garage_outlet_e", "east wall", [94.44, 29.0], 270)):
    items.append(dict(id=_id, name=f"Garage outlet, {_nm}", category="Electrical", system="electrical.power", room="Garage", layer="electrical",
        builder="outlet", size=[2.75, 4.5, 0.3], gfi=True, wp=False, volts=120, surface=True, at=_at + [_GOZ], facing=_f,
        info=dict(model="Duplex receptacle in a surface box, GFCI protected (PLANNED, spot ASSUMED)", specs=[["Height", "48 in to the centre"], ["On", "A wall post"]],
            notes=["Added for the owner 12/22/2026. Not on U-11, which leaves the garage to a separate design."])))
for _k, _gx in enumerate(CFG["garage"]["overhead_doors"]):
    items.append(dict(id=f"garage_outlet_opener_{_k + 1}", name=f"Door opener outlet, {'west' if _k == 0 else 'east'} bay", category="Electrical", system="electrical.power", room="Garage", layer="electrical",
        builder="ceiling_outlet", size=[4.0, 2.0, 4.0], at=[round(CFG["garage"]["rect"][0] + _gx[0] + _gx[1] / 2, 3), 31.5, 8.1], facing=0,
        info=dict(model="Receptacle under the roof trusses for a garage door opener, GFCI protected (PLANNED, spot ASSUMED)", specs=[["Where", "Middle of the bay, about 11 ft in from the door"]],
            notes=["Added for the owner 12/22/2026. Openers are not picked yet; move it to suit the opener's cord."])))

# What the electrician needs at the switches, whichever switch brand is picked (12/22/2026).
ROUGH_NOTE = "At rough in: a deep box and a neutral here, and 3 wire cable (14/3, or 12/3 on a 20 A circuit) to any other switch that shares these lights."
FAN_NOTE = "The fan needs unswitched power: its speed and light run by radio (Bond), so never put a dimmer or a wall switch in its feed."
# What each switch does (12/28/2026, owner: no two switches in a room may do the same job, and each says what it is for).
# Read off the dashed lines on U-11, with the lights added since. One entry per paddle, left to right as you face the plate.
SWITCH_JOBS = {
    1: ["Living room ceiling lights (3-way)", "Living room coves and sconces", "Living room fan speed"],
    2: ["Fan light", "Fan speed"], 4: ["Fan light", "Fan speed"], 6: ["Fan light", "Fan speed"], 8: ["Bedroom ceiling light and fan light", "Fan speed"],
    9: ["West bedroom closet light"], 10: ["North bedroom closet light"], 11: ["Hall bath lights"],
    12: ["Bedroom hall lights (3-way)"], 13: ["Great room ceiling lights (4-way)"], 14: ["Powder room lights"],
    15: ["Vanity sconces and bath ceiling light"], 16: ["Toilet room light"], 17: ["Shower lights and niche light"],
    18: ["Closet light, bedroom side"], 21: ["Closet light, over the shelves"],
    19: ["Laundry light (3-way)"], 20: ["Laundry light (3-way)"],
    22: ["Front hall light"], 23: ["Great room ceiling lights (4-way)"], 24: ["Kitchen lights (3-way)", "Light outside the west door"],
    25: ["Pantry light"], 26: ["Front porch lights"], 27: ["Great room ceiling lights (4-way)"], 28: ["Patio lights"],
    29: ["Living room ceiling lights (3-way)", "Loft lights (3-way)"], 30: ["Utility room light"], 31: ["Loft lights (3-way)"], 32: ["Attic lights"],
    33: ["Kitchen lights (3-way)", "Dining lights"], 34: ["Bedroom hall lights (3-way)"]}
# Lights that go on and off together in the walkthrough, where that isn't every light in a room: key -> (label, lights).
_WASH = [f"shower_wash_{s}{n}" for s in "we" for n in (1, 2, 3)]
LIGHT_SETS = {
    "Living ceiling": ("Living room ceiling lights", ["can_light_09", "can_light_10"]),
    "Living soft": ("Living room coves and sconces", ["cove_living_north", "cove_living_clerestory", "sconce_living_w", "sconce_living_e"]),
    "Great room ceiling": ("Great room ceiling lights", ["can_light_03", "can_light_05", "pendant_entry", "can_light_08"]),
    "Dining ceiling": ("Dining ceiling lights", ["can_light_04", "can_light_06"]),
    "Dining table": ("Light over the dining table", ["fan_family"]),
    "Bedroom 1 ceiling": ("Bedroom ceiling light and fan light", ["can_light_11", "fan_bed1"]),
    "Bedroom 1 sconces": ("Bedside sconces", ["sconce_bed1_n", "sconce_bed1_s"]),
    "Study panels": ("Camera light panels", ["study_panel_key", "study_panel_fill"]),
    "Bath 1 vanity": ("Vanity sconces and bath ceiling light", ["can_light_15", "sconce_bath1_n", "sconce_bath1_s"] if MASTER_WIDE else ["can_light_15", "sconce_bath1_n", "sconce_bath1_m", "sconce_bath1_s"]),
    "Bath 1 toilet": ("Toilet room light", ["can_light_17"]),
    "Bath 1 shower": ("Shower lights", _WASH),
    "Closet 1 bedroom side": ("Closet light, bedroom side", ["can_light_23"]),
    "Closet 1 shelves": ("Closet light, over the shelves", ["can_light_24"])}
# What each paddle works in the walkthrough, in the order of SWITCH_JOBS: light sets (or a room with one set), or the ceiling fan itself.
_GREAT = ["Great room ceiling", "Dining ceiling"]
_KITCHEN = ["Kitchen", "Kitchen pendants:island"]
SWITCH_WORKS = {
    1: [["Living ceiling"], ["Living soft"], "fan_living"], 2: [["Bedroom 3"], "fan_bed3"], 4: [["Bedroom 2"], "fan_bed2"], 6: [["Bedroom 4 / study"], "fan_study"],
    8: [["Bedroom 1 ceiling"], "fan_bed1"], 9: [["Closet 3"]], 10: [["Closet 2"]], 11: [["Bath 2"]], 12: [["Hall 2"]], 13: [_GREAT], 14: [["Powder"]],
    15: [["Bath 1 vanity"]], 16: [["Bath 1 toilet"]], 17: [["Bath 1 shower", "Bath 1 niche"]], 18: [["Closet 1 bedroom side"]], 21: [["Closet 1 shelves"]],
    19: [["Laundry"]], 20: [["Laundry"]], 22: [["Hall 1"]], 23: [_GREAT], 24: [_KITCHEN, ["West door light"]], 25: [["Pantry"]], 26: [["Porch"]], 27: [_GREAT],
    28: [["Outside lights"]], 29: [["Living ceiling"], ["Loft"]], 30: [["Utility"]], 31: [["Loft"]], 32: [["Attic"]], 33: [_KITCHEN, ["Dining ceiling", "Dining table"]], 34: [["Hall 2"]]}
FAN_SWITCH = {f"elec_switch_{n:02d}" for n, js in SWITCH_JOBS.items() if any("an speed" in q for q in js)}
FAN_LIGHT_SWITCH = {"elec_switch_02", "elec_switch_04", "elec_switch_06"}
FAN_LIGHT_NOTE = ("The room's only built in light is the fan's (owner, 12/2026), and it runs by radio. To work it from the wall with Home Assistant down, put Minka's WC400 wall "
                  "control in place of the fan speed paddle (a lighting dealer lists it as an option for this fan; its wiring is to be confirmed). The Inovelli paddles run the fan and its light through Home Assistant and Bond. "
                  "Electrical code asks for a wall switched light or outlet in every bedroom: the electrician should confirm the wall control counts, or switch the table lamp's outlet here.")
for _it in items:
    if _it["id"] in FAN_LIGHT_SWITCH:
        _it["info"]["notes"] = [n for n in _it["info"]["notes"] if n != LIGHT_PLAN_NOTE and not n.startswith("Bindings are set once")] + [FAN_LIGHT_NOTE]
        _it["info"]["specs"] = [q if q[0] != "Mode" else ["Mode", "Fan and fan light by radio: no Zigbee lights to bind in this room"] for q in _it["info"]["specs"]]
    if _it["builder"] == "switch_plate":
        _it["info"]["notes"].append(ROUGH_NOTE)
        if _it["id"] in FAN_SWITCH:
            _it["info"]["notes"].append("Join the fan's feed straight through in this box, hot all the time. The fan speed paddle only sends a radio command, through Home Assistant and Bond.")
    elif _it["builder"] == "ceiling_fan":
        _it["info"]["notes"].insert(0, FAN_NOTE)

for _it in items:                                 # name and label every switch by what it does
    if _it["builder"] != "switch_plate" or not _it["id"].startswith("elec_switch_"):
        continue
    _n = int(_it["id"][-2:])
    _js = SWITCH_JOBS[_n]                         # a new switch must be given a job here
    assert len(_js) == _it.get("gangs", 1), (_it["id"], _js)
    assert len(SWITCH_WORKS[_n]) == len(_js), _it["id"]
    _it["paddles"] = [dict(label=q, fan=w) if isinstance(w, str) else dict(label=q, lights=w) for q, w in zip(_js, SWITCH_WORKS[_n])]
    _it["name"] = ("Switch: " if len(_js) == 1 else f"{len(_js)} gang switch: ") + ", ".join([_js[0]] + [q[0].lower() + q[1:] for q in _js[1:]])
    _it["info"]["specs"] = ([["Controls", _js[0]]] if len(_js) == 1 else [[w, q] for w, q in zip(("Left", "Middle", "Right") if len(_js) == 3 else ("Left", "Right"), _js)]) + _it["info"]["specs"]
    _it["info"]["notes"] = [q for q in _it["info"]["notes"] if not q.startswith("U-11 marks some of these 3-way")] + (["A 3-way or 4-way set gets an Inovelli Aux switch or a second Blue bound to the first."] if "way)" in " ".join(_js) else [])
    if _n in (9, 10):
        _it["info"]["specs"] = [q if q[0] != "Mode" else ["Mode", "Normal mode: it cuts real power to a plain light"] for q in _it["info"]["specs"]]
for _key, (_label, _ids) in LIGHT_SETS.items():
    for _it in items:
        if _it["id"] in _ids:
            _it["light_set"], _it["light_set_label"] = _key, _label
_same = [q["id"] for q in items if q.get("paddles") and len({json.dumps(w.get("lights", w.get("fan"))) for w in q["paddles"]}) < len(q["paddles"])]
assert not _same, f"two paddles on one plate work the same thing: {_same}"
_dup = [(_it["room"], q) for _it in items if _it["id"].startswith("elec_switch_") for q in SWITCH_JOBS[int(_it["id"][-2:])] if "way)" not in q]
assert len(_dup) == len(set(_dup)), "two switches in one room do the same job"
out = dict(
    meta=dict(units="plan feet for positions, inches for sizes", generated_by="model/make_equipment.py",
              sources=["M-10 mechanical plan 07/30/2026 (preliminary)", "U-11 and U-12 sealed utility plans", "Geo-Hydro quotes the supplier's quotes", "Appliance shortlist 11/15/2026"],
              **FAN_META),
    levels=[dict(id="main", name="Main floor", cut_ft=8.85), dict(id="truss", name="Floor trusses", cut_ft=round(CEIL + TRUSS_IN / 12 - 0.03, 2)),
            dict(id="upper", name="Loft and attic", cut_ft=16.0), dict(id="all", name="Whole house", cut_ft=None)],
    items=items, runs=runs, ducts=ducts, trusses=trusses, **(dict(starlink=STARLINK) if STARLINK else {}))
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "models", "equipment.json")
with open(path, "w") as f:
    json.dump(out, f, indent=1)
print(f"wrote {os.path.normpath(path)}: {len(items)} items, {len(runs)} pipe runs, {len(ducts)} ducts")
