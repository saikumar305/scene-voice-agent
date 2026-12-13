# Editing with a narration track

Install Python 3.11+ and FFmpeg with ffprobe and libx264 on PATH.
Use a local WAV and any number of local images and video files.
For your own YouTube uploads, use YouTube Studio → Content → ⋮ → Download.
For others' footage, obtain a permitted copy from the creator or a licensed
source and follow its attribution and reuse terms. A watch URL is not a media file.

Place media next to the timeline or in its media folder. Example timeline.json

```json
{
  "audio":"Metro-Kokoro.wav",
  "subtitles":"Metro-Kokoro.srt",
  "shots":[
    {"at":0,"file":"media/01.jpg"},
    {"at":6.9,"file":"media/train.mp4","in":12},
    {"at":14.162,"file":"media/02.mp4","in":4}
  ]
}
```

In the Metro kit, edit the supplied timeline.json. Each cue describes the intended
visual. Replace the file paths with local files. Change extensions as needed.
Add shots inside long scenes every few seconds when the subject changes.
Times are seconds. "at" starts a shot on the narration timeline, "in" skips
into the source clip. Shots run to the next start, or the end of the WAV.
Stills hold. Short clips freeze on their final frame. Clip audio is muted.
Prefer footage long enough to cover each slot. Re-time the list if the narration changes.

Run from the extracted folder in a terminal.

```sh
python3 video.py timeline.json final.mp4
```

The output is 1080p30 H.264 with AAC narration. Images retain their aspect
ratio with black padding as needed. The optional subtitles field adds a
selectable track. For YouTube, also upload the SRT in Studio under Subtitles.
Use a fresh output name for each export.
