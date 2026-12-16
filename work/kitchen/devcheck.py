import bpy
prefs = bpy.context.preferences.addons['cycles'].preferences
for t in ('OPTIX','CUDA'):
    try:
        prefs.compute_device_type = t
        prefs.get_devices()
        print("TYPE", t, [(d.name, d.type) for d in prefs.devices])
    except Exception as e:
        print("ERR", t, e)
