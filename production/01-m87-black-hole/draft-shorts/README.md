# Rough cuts, not final uploads

These are low-resolution, preliminary motion edits made from AI-generated still illustrations, draft voice and original synthesized music. They are not the requested professional finished Shorts; captions, visual movement, licence/service-term checks, listening and final QC are missing. Do not upload them.

Re-render with Python 3 plus Pillow and imageio-ffmpeg:

```sh
python production/01-m87-black-hole/render_shorts_draft.py
```

The script writes disposable resized source frames to `_frames/`, then outputs the rough-cut MP4 files and performs a full FFmpeg decode. Files are labelled ROUGH CUT and illustrations are labelled in-frame.
