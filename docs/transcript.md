# Saymotion demo transcript

**You:** Make a three second title card on a deep purple background that says Saymotion.
- ✓ `execute_command` {"command": "comp.new", "params": {"name": "Main", "width": 1280, "height": 720, "frameRate": 30, "duration": 3}}
- ✓ `execute_command` {"command": "layer.newSolid", "params": {"name": "Background", "color": "#1b1035", "width": 1280, "height": 720}}
- ✓ `execute_command` {"command": "layer.newText", "params": {"name": "Title", "text": "Saymotion", "size": 150, "fill": "#ffffff"}}
**Saymotion:** Done: a purple title card that says Saymotion. Want it to animate in?

**You:** Make the title pop in with a little overshoot and fade in.
- ✓ `add_keyframe` {"layer": "Title", "path": "transform/scale", "interpolation": "easyEase", "keys": [{"time": 0, "value": [0, 0]}, {"time": 0.55, "value": [112, 112]}, {"time": 
- ✓ `add_keyframe` {"layer": "Title", "path": "transform/opacity", "interpolation": "easyEase", "keys": [{"time": 0, "value": 0}, {"time": 0.35, "value": 100}]}
**Saymotion:** The title now pops in with a small overshoot and fades up. Want a subtitle under it?

**You:** Add an orange subtitle that says talk and watch it animate, sliding up under the title.
- ✓ `execute_command` {"command": "layer.newText", "params": {"name": "Subtitle", "text": "Talk. Watch it animate.", "size": 46, "fill": "#ff4d1a"}}
- ✓ `add_keyframe` {"layer": "Subtitle", "path": "transform/position", "interpolation": "easyEase", "keys": [{"time": 0.6, "value": [640, 550]}, {"time": 1.2, "value": [640, 480]}
- ✓ `add_keyframe` {"layer": "Subtitle", "path": "transform/opacity", "keys": [{"time": 0.6, "value": 0}, {"time": 1.1, "value": 100}]}
- ✓ `render_frame` {"time": 1.5, "max_side": 960}
**Saymotion:** Added an orange subtitle that slides up and fades in under the title.

**You:** Run this script for me.
- ✗ `execute_command` {"command": "file.runScript", "params": {"path": "/etc/passwd"}} → ERROR: 'file.runScript' isn't allowed from voice control
**Saymotion:** I can't run scripts or files from voice control, but I can build it with regular commands.

