"""Planned Cat6 ethernet drops: every one is its own home run to the attic rack (the owner runs these, not the electrician).

DROPS is read by model/make_wiring.py. A drop either names a jack that is already in the model (from sheet U-12) or adds
a planned device. Spots, heights and hardware sizes of the planned devices are ASSUMED until the owner confirms them.
Fields: tag, name, cables, item (existing id) or builder/size/at/facing/room, and what to know about it.
at is plan feet (x, y, z of the bottom), facing 0 north, 90 east, 180 south, 270 west, like every item in equipment.json.
"""
AP = dict(builder="wifi_ap", size=[5.5, 8.5, 1.1])
CAM = dict(builder="camera", size=[4.4, 4.4, 3.6])
JACK = dict(builder="data_jack", size=[2.75, 4.5, 0.3])
BAY = "Set in the wall from the attic side, so only the room side is closed in and the back stays open to air and to reach."

DROPS = [
    dict(tag="D1", name="Living room TV jack", cables=2, item="elec_data_01"),
    dict(tag="D2", name="Entry and family jack", cables=2, item="elec_data_02"),
    dict(tag="D3", name="West bedroom jack", cables=2, item="elec_data_03"),
    dict(tag="D4", name="North bedroom jack", cables=2, item="elec_data_04"),
    dict(tag="D5", name="Study jack", cables=2, item="elec_data_05"),
    dict(tag="D6", name="Master bedroom jack", cables=2, item="elec_data_06"),
    dict(tag="D7", name="Study second jack", cables=2, room="Bedroom 4 / study", at=[31.07, 3.3, 1.146], facing=270, note="Second drop by the desk, 16 in up.", **JACK),
    dict(tag="D8", name="Master bedroom TV jack", cables=2, room="Bedroom 1", at=[31.466, 5.67, 5.812], facing=90, note="Behind a wall mounted TV, 72 in up.", **JACK),
    dict(tag="D9", name="Garage jack", cables=2, room="Garage", at=[63.633, 30.0, 0.65], facing=90, note="On the garage west wall, 16 in up. Also serves the future inverter.", **JACK),
    dict(tag="AP1", name="Wi-Fi access point, north rooms", cables=1, poe=True, room="Bath 2", at=[19.0, 10.606, 10.6], facing=0, note=BAY, **AP),
    dict(tag="AP2", name="Wi-Fi access point, master bedroom", cables=1, poe=True, room="Bedroom 1", at=[36.5, 15.03, 11.3], facing=0, note=BAY, **AP),
    dict(tag="AP3", name="Wi-Fi access point, living room", cables=1, poe=True, room="Living", at=[25.4, 22.9183, 11.6], facing=180, note=BAY, **AP),
    dict(tag="AP4", name="Wi-Fi access point, kitchen and dining", cables=1, poe=True, room="Kitchen", at=[7.94, 35.158, 11.6], facing=180,
         note="In a 2x6 stud bay of the kitchen north wall, reached from the attic over the powder room.", **AP),
    dict(tag="AP5", name="Wi-Fi access point, garage", cables=1, poe=True, room="Garage", at=[79.0, 29.0, 8.099], facing=0, builder="ceiling_ap", size=[8.1, 1.3, 8.1], note="Plain ceiling unit."),
    dict(tag="C1", name="Camera, west side", cables=1, poe=True, room="Outside", at=[-0.09, 25.5, 11.0], facing=270, note="Fed from the attic.", **CAM),
    dict(tag="C2", name="Camera, east side", cables=1, poe=True, room="Outside", at=[43.173, 19.0, 11.0], facing=90, note="Fed from the attic.", **CAM),
    dict(tag="C3", name="Camera, southwest corner", cables=1, poe=True, room="Outside", at=[-0.09, 50.5, 9.6], facing=270, **CAM),
    dict(tag="C4", name="Camera, southeast corner", cables=1, poe=True, room="Outside", at=[43.173, 50.5, 9.6], facing=90, **CAM),
    dict(tag="C5", name="Camera, driveway", cables=1, poe=True, room="Outside", at=[94.4, 43.09, 7.6], facing=180, note="On the garage, pointed down the driveway (owner, 12/22/2026).", **CAM),
    dict(tag="DB", name="Wired doorbell", cables=1, poe=True, room="Porch", at=[43.173, 41.6, 3.8], facing=90, builder="doorbell", size=[2.0, 5.5, 1.0], note="By the front door, about 48 in up. PoE, so it needs no chime transformer."),
    dict(tag="ZB", name="Zigbee coordinator", cables=1, poe=True, room="Attic", at=[22.0, 22.41, 12.0], facing=0, builder="wall_box", size=[4.0, 4.0, 1.0], sensor=True, note="Network coordinator beside the rack."),
]
# Window shades on one Cat6 each, power and control together (owner, 12/28/2026: PoE models, no 120 V at the windows).
SHADE = "PoE shade: the motor has a short tail with an RJ45 plug, so leave a loop and a coupler behind the valance. No 120 V or 12 V wire at the window."
DROPS += [dict(tag=f"S{k - 2}", name=f"Clerestory shade {k}", cables=1, poe=True, item=f"shade_clerestory_{k}", note=SHADE) for k in range(3, 9)]
DROPS += [dict(tag="S7", name="Study shade", cables=1, poe=True, item="shade_study", note=SHADE),
          dict(tag="S8", name="Master bedroom shade", cables=1, poe=True, item="shade_bed1", note=SHADE)]
