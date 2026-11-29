"""ClariPixel's background worker. Each invocation owns one job."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, urljoin, urlsplit

SPACE = "https://kandinskylab-kandinsky-imagesr-2-0-demo.hf.space"
MODEL = "kandinskylab/Kandinsky-ImageSR-2.0-GGUF"
REVISION = "c81ed13a3095b61319473e1c32ae620e0a68db9d"
WEIGHTS = "Kandinsky-ImageSR-2.0-x1-Q8_0.gguf"
WHEEL = "kandinsky_image_sr-1.1.1-py3-none-any.whl"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "claripixel"
PYTHON = DATA / "runtime/bin/python"
MARKER = DATA / "q8-v1.ready"
BUNDLE = DATA / "model"


def status(message):
    print(message, flush=True)


def run(args):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout.strip()[-1500:] or f"{args[0]} failed.")


def pipeline():
    from kandinsky_image_sr.quantization import load_quantized_pipeline
    return load_quantized_pipeline(str(BUNDLE), BUNDLE / WEIGHTS, "cuda")


def enhance_local(image, scale, creativity):
    import torch
    from kandinsky_image_sr.image_processor import image_to_tensor, tensor_to_pil
    from kandinsky_image_sr.tiling import boundary_aware_window, pad_to_min_tile, tile_positions

    try:
        model = pipeline()
        tile = int(model.config.tile_size)
        input_tile = tile // scale
        stride = max(1, int(input_tile * (1 - model.config.overlap)))
        pixels, height, width = pad_to_min_tile(image_to_tensor(image), input_tile)
        rows = tile_positions(pixels.shape[-2], input_tile, stride)
        cols = tile_positions(pixels.shape[-1], input_tile, stride)
        total = len(rows) * len(cols)

        # Keep the model's tile grid and blend weights. Only the current tile
        # needs GPU memory; the full-resolution color and weight sums live in RAM.
        shape = (pixels.shape[-2] * scale, pixels.shape[-1] * scale)
        colors = torch.zeros((1, 3, *shape), dtype=torch.float32, device="cpu")
        weights = torch.zeros(shape, dtype=torch.float32, device="cpu")
        for i, y in enumerate(rows):
            for j, x in enumerate(cols):
                status(f"Enhancing tile {i * len(cols) + j + 1} of {total} on your GPU…")
                patch = pixels[:, :, y:y + input_tile, x:x + input_tile]
                prediction = model(patch, upscale_factor=scale, creativity=creativity, output_type="pt").images
                window = boundary_aware_window(tile, tile, top=i == 0, bottom=i == len(rows) - 1,
                                               left=j == 0, right=j == len(cols) - 1, device="cpu")
                ys = slice(y * scale, y * scale + tile)
                xs = slice(x * scale, x * scale + tile)
                colors[:, :, ys, xs].addcmul_(prediction, window)
                weights[ys, xs].add_(window)
        colors.div_(weights.clamp_min_(1e-6))
        return tensor_to_pil(colors[:, :, :height * scale, :width * scale])
    except torch.cuda.OutOfMemoryError:
        raise RuntimeError("There is too little free GPU memory for one tile. Close other GPU applications and retry.") from None


def setup():
    if not shutil.which("nvidia-smi") or subprocess.run(
        ["nvidia-smi", "-L"], capture_output=True
    ).returncode:
        raise RuntimeError("The NVIDIA GPU is unavailable. Check that nvidia-smi works on the desktop.")
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "setup.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Local setup is running in another window.") from None
        status("Installing the local CUDA runtime…")
        if not PYTHON.exists():
            run(["uv", "venv", "--python", "3.12", str(PYTHON.parents[1])])
        run(["uv", "pip", "install", "--python", str(PYTHON), "--torch-backend", "cu128",
             "torch==2.10.0", f"kandinsky-image-sr[gguf] @ https://huggingface.co/{MODEL}/resolve/{REVISION}/python/{WHEEL}"])
        status("Downloading the 4.4 GB Q8 model…")
        result = subprocess.run([str(PYTHON), "-u", __file__, "check-model"])
        if result.returncode:
            raise RuntimeError("Model setup failed. See the preceding error.")
        MARKER.touch()


def check_model():
    import torch
    from huggingface_hub import snapshot_download
    from PIL import Image
    if not torch.cuda.is_available():
        raise RuntimeError("PyTorch could not access the NVIDIA GPU.")
    snapshot_download(MODEL, revision=REVISION, local_dir=str(BUNDLE), allow_patterns=[
        WEIGHTS, "model_index.json", "transformer/*.json", "vae/*"
    ])
    status("Testing a small image on your GPU…")
    enhanced = enhance_local(Image.new("RGB", (64, 64)), 2, 4)
    if enhanced.size != (128, 128):
        raise RuntimeError("The local model returned an unexpected image size.")


def model_file(lines):
    event = ""
    for line in lines:
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:") and event in {"complete", "error"}:
            data = json.loads(line[5:])
            if event == "error":
                reason = data.get("error") if isinstance(data, dict) else data
                raise RuntimeError(str(reason or "The Space could not complete the job. Check its GPU quota and try again."))
            # The left slider image is bicubic. The right image is ImageSR.
            pair = data[0]
            if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[1], dict):
                raise ValueError("The Space returned an unexpected comparison format.")
            return pair[1]
    raise RuntimeError("The Space disconnected before the image was ready.")


def hosted(photo, output, scale, creativity, session):
    api = SPACE + "/gradio_api"
    status("Uploading to Hugging Face…")
    with photo.open("rb") as file:
        response = session.post(api + "/upload", files={"files": ("photo.png", file, "image/png")}, timeout=(20, 120))
    response.raise_for_status()
    path = response.json()[0]
    image = {"path": path, "orig_name": "photo.png", "meta": {"_type": "gradio.FileData"}}
    response = session.post(api + "/call/enhance", json={"data": [image, scale, creativity]}, timeout=(20, 90))
    response.raise_for_status()
    event_id = quote(response.json()["event_id"], safe="")
    status("Waiting for Kandinsky on Hugging Face…")
    with session.get(f"{api}/call/enhance/{event_id}", stream=True, timeout=(20, 180)) as events:
        events.raise_for_status()
        events.encoding = "utf-8"
        result = model_file(events.iter_lines(decode_unicode=True))
    url = result.get("url") or f"{api}/file=" + quote(result["path"])
    url = urljoin(SPACE, url)
    if urlsplit(url).netloc != urlsplit(SPACE).netloc or urlsplit(url).scheme != "https":
        raise ValueError("Unexpected result address from the Space.")
    status("Downloading the enhanced photo…")
    with session.get(url, stream=True, timeout=(20, 120)) as response:
        response.raise_for_status()
        with output.open("wb") as file:
            for chunk in response.iter_content(256 * 1024):
                file.write(chunk)


def enhance(args):
    status("Preparing photo…")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        prepared = Path(temp) / "photo.png"
        side = 8192 // args.scale
        # Read via stdin so a filename cannot be interpreted as an ImageMagick expression.
        with args.input.open("rb") as source:
            subprocess.run(["magick", "-[0]", "-auto-orient", "-colorspace", "sRGB",
                            "-resize", f"{side}x{side}>", "-strip", "PNG24:" + str(prepared)],
                           stdin=source, check=True)
        if args.mode == "cloud":
            import requests
            try:
                with requests.Session() as session:
                    hosted(prepared, args.output, args.scale, args.creativity, session)
            except requests.Timeout:
                raise RuntimeError("Hugging Face timed out. Try Enhance again.") from None
            except requests.ConnectionError:
                raise RuntimeError("Could not reach Hugging Face. Check your internet connection and try again.") from None
        else:
            os.environ["HF_HUB_OFFLINE"] = "1"
            status("Enhancing on your NVIDIA GPU…")
            result = enhance_local(str(prepared), args.scale, args.creativity)
            status("Writing the enhanced PNG…")
            result.save(args.output, format="PNG")
        # Decode the whole PNG before reporting success, including its final chunks.
        run(["magick", "PNG:" + str(args.output), "null:"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["cloud", "local", "setup", "check-model"])
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("scale", type=int, choices=[2, 4], nargs="?")
    parser.add_argument("creativity", type=int, choices=range(9), nargs="?")
    args = parser.parse_args()
    if args.mode == "setup":
        setup()
    elif args.mode == "check-model":
        check_model()
    elif None in (args.input, args.output, args.scale, args.creativity):
        parser.error("Supply an input, output, scale and creativity.")
    else:
        enhance(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
