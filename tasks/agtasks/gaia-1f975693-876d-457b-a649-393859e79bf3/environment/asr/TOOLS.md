# Available Local Tools

当前 environment 提供离线 English ASR,通过已有 `bash` tool 调用:

```bash
effbench-asr --help
effbench-asr /app/files/1f975693-876d-457b-a649-393859e79bf3.mp3 --output /app/transcript.json
```

输出 JSON 包含 transcript text,带时间戳的 segments 和执行 metadata.不指定 `--output`
则写到 stdout.工具不会判断 task 答案或自动写 `/app/answer.txt`,需要自行阅读和处理转写结果.

模型是预装的 `small.en`,固定 CPU int8,CT2 `cpu_threads=2`,单 worker,不访问网络.
每次命令独立加载模型.转写可能有识别错误,不是 ground truth.输入文件和 image 中未预置 transcript.
