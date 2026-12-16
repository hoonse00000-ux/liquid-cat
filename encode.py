"""Encode the rendered side-view JPEG frames into game videos with Blender's sequencer.

blender.exe -b --factory-startup --python-exit-code 1 -P encode.py -- <frames_dir> <out_dir>
Uses <frames_dir>/order.txt for the frame order when present (main clip + stop/start segments),
else every .jpg sorted. Writes side_hq.mp4 (1920x1080) and side_m.mp4 (1280x720), plus poster.jpg.
"""
import sys, os
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
src, out = os.path.abspath(argv[0]), os.path.abspath(argv[1])
NAME = argv[2] if len(argv) > 2 else "side"     # view name -> <name>_hq.mp4 / <name>_m.mp4
os.makedirs(out, exist_ok=True)
order_path = os.path.join(src, "order.txt")
if os.path.exists(order_path):
    files = [l.strip() for l in open(order_path) if l.strip()]
else:
    files = sorted(f for f in os.listdir(src) if f.lower().endswith(".jpg"))
missing = [f for f in set(files) if not os.path.exists(os.path.join(src, f))]
if missing:
    raise SystemExit("missing frames: %s" % sorted(missing)[:10])

sc = bpy.context.scene
sc.render.fps = 24
sc.frame_start, sc.frame_end = 1, len(files)
se = sc.sequence_editor_create()
strips = getattr(se, "strips", None) or se.sequences
st = strips.new_image("seq", os.path.join(src, files[0]), channel=1, frame_start=1)
for f in files[1:]:
    st.elements.append(f)
st.frame_final_duration = len(files)
sc.render.use_sequencer = True
sc.render.use_compositing = False
_probe = bpy.data.images.load(os.path.join(src, files[0]))
SRC_W = _probe.size[0]
bpy.data.images.remove(_probe)


def encode(name, w, h, crf):
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    # image strips keep their pixel size: scale the frames to the output (otherwise a centre crop)
    st.transform.scale_x = st.transform.scale_y = w / SRC_W
    r.image_settings.file_format = "FFMPEG"
    ff = r.ffmpeg
    ff.format = "MPEG4"
    ff.codec = "H264"
    ff.constant_rate_factor = crf
    ff.ffmpeg_preset = "BEST"
    ff.gopsize = 12            # frequent keyframes -> quick seeks between segments
    ff.use_max_b_frames = True
    ff.max_b_frames = 0        # simple decode, exact pause points
    ff.audio_codec = "NONE"
    r.filepath = os.path.join(out, name)
    bpy.ops.render.render(animation=True)


encode(NAME + "_hq.mp4", 1920, 1080, "HIGH")
encode(NAME + "_m.mp4", 1280, 720, "HIGH")

if NAME == "side":
    # poster (first frame, small) for the blurred backdrop
    img = bpy.data.images.load(os.path.join(src, files[0]))
    img.scale(640, 360)
    img.filepath_raw = os.path.join(out, "poster.jpg")
    img.file_format = "JPEG"
    img.save()
print("ENCODED", len(files), "frames", os.listdir(out))
