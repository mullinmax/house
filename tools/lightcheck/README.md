# Lighting check

Finds lighting bugs by comparing the walkthrough with Blender at random spots: same house, same lights, same camera rays,
tiny 16 x 9 pictures.

    python3 model/build.py
    pip install bpy numpy pillow                       # once, in a virtual environment
    node tools/lightshots/shots.mjs --out /tmp/lc --prefix day_ --views tools/lightcheck/sample.js \
         --size 320x180 --wait 500 --query "dpr=1&n=100&seed=1&state=day"          # state: day, night or open (doors)
    python tools/lightcheck/check.py /tmp/lc day --spp 128
    python tools/lightcheck/report.py /tmp/lc          # worst spots, with ?v= links to stand in them
    python tools/lightcheck/sheet.py /tmp/lc worst.png # drawn (left) against Blender (right)

`--gpu` on shots.mjs draws on a real graphics card. `&spot=x,y,eye&aim=yaw,pitch` adds one spot of your own.
One stop is a factor of two. The walkthrough keeps one to four bounce probes a room, so half a stop here and there is
normal; a whole room off by more than one and a half stops is a bug. Not bugs: rooms with next to no light, where a stray bit
of bounce is all there is, and open door leaves, which the walkthrough lets light through (left out in Blender too).

`rooms.mjs` is the quick part (no browser, runs in CI): every spot in the house belongs to a room.
