import json
import sys

from faster_whisper import WhisperModel


def main():
    if len(sys.argv) != 4:
        raise SystemExit("Usage: transcribe_faster_whisper.py VIDEO MODEL OUTPUT_JSON")

    video_path, model_name, output_path = sys.argv[1:]
    if model_name == "large":
        model_name = "large-v3"

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(video_path, beam_size=5)
    output_segments = []
    text_parts = []
    for segment in segments:
        text = segment.text.strip()
        text_parts.append(text)
        output_segments.append(
            {
                "start": segment.start,
                "end": segment.end,
                "text": text,
            }
        )

    with open(output_path, "w", encoding="utf-8") as output:
        json.dump(
            {
                "text": " ".join(text_parts),
                "segments": output_segments,
                "language": info.language,
            },
            output,
            ensure_ascii=False,
        )


if __name__ == "__main__":
    main()
