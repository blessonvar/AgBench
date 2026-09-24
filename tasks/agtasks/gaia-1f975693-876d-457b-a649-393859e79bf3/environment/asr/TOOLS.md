# Available Local Tools

The current environment provides offline English ASR through the existing `bash` tool:

```bash
effbench-asr --help
effbench-asr /app/files/1f975693-876d-457b-a649-393859e79bf3.mp3 --output /app/transcript.json
```

Output JSON contains transcript text, timestamped segments, and execution metadata. Without `--output`, the tool
otherwise writes to stdout. The tool neither evaluates task answers nor writes `/app/answer.txt` automatically; interpret the transcript yourself.

The preinstalled model is `small.en`, using fixed CPU int8, CT2 `cpu_threads=2`, one worker, and no network access.
Each command loads the model independently. Transcription may contain recognition errors and is not ground truth. Input files and the image contain no precomputed transcript.
