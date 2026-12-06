# Preview animation (Blender)

A short clip of the robot built from the CAD parts on the sim kinematic tree, to rate proportions, look and motion.
It is **kinematic**: scripted joint angles, no dynamics, no policy, no balance, no servo. The robot has no ankle roll,
so the lateral weight shift of a real step is not shown. Nucleo and shield placeholders are hidden (D24 removed them).

```bash
# 1. assembly model from the current STLs (repo venv)
.venv/bin/python tools/cad/assembly_view.py --no-png --no-glb
# 2. record the motion (stand, 2 squats, 4 marching steps; 11.5 s at 30 fps)
.venv/bin/python tools/anim/record_motion.py --out /tmp/motion.npz
# 3. render frames headless (Blender 4.2+, tested 5.3), one still first to check the framing
blender -b -P tools/anim/blender_scene.py -- /tmp/motion.npz /tmp/frames --still 100 --res 960x540
blender -b -P tools/anim/blender_scene.py -- /tmp/motion.npz /tmp/frames --res 1280x720 --samples 16
# 4. encode
ffmpeg -framerate 30 -i /tmp/frames/f_%04d.png -c:v libx264 -pix_fmt yuv420p -crf 20 pebble_walker_preview.mp4
```

Rerun after every geometry change (steps 1-4); the clip is generated, never edited. Colours are a first guess.
`python3 -I tools/anim/record_motion.py --selftest` checks the pose script without MuJoCo.
