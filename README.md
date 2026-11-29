# ClariPixel

ClariPixel is a Linux desktop app for enlarging photos with Kandinsky ImageSR 2.0. Open an image, upscale it 2× or 4×, compare the result with the original, and save a full-resolution PNG or JPEG. Run the model on an NVIDIA GPU for offline processing, or use Kandinsky Lab’s Hugging Face Space.

![ClariPixel showing a completed local 2× upscale of Hokusai’s The Great Wave](docs/screenshots/enhanced.png)

<details>
<summary>See the original in ClariPixel</summary>

![ClariPixel showing the original print before enhancement](docs/screenshots/original.png)

</details>

The screenshots show a 512-pixel-wide copy of Katsushika Hokusai’s *Under the Wave off Kanagawa* and its 2× local upscale. The source print is in the public domain. [View the original at The Metropolitan Museum of Art](https://www.metmuseum.org/art/collection/search/45434)

## Install on Arch Linux or Omarchy

ClariPixel uses C++17, CMake, Qt 6 Quick, ImageMagick 7, Python 3 and Requests. File dialogs use the XDG desktop portal and your desktop’s file chooser backend.

```sh
sudo pacman -S --needed base-devel cmake git qt6-base qt6-declarative qt6-svg qt6-imageformats qt6-wayland imagemagick python python-requests xdg-desktop-portal
git clone https://github.com/MattyGPT/claripixel.git
cd claripixel
bin/test
cmake --install build --prefix "$HOME/.local"
```

Open **ClariPixel** from your app launcher. You can also run `./build/claripixel` directly, optionally passing a photo path.

## Choose where to process photos

| Mode | How it works |
| --- | --- |
| **Hugging Face** | Click **Enhance** to upload a copy of the selected photo to Kandinsky Lab’s public Space. ClariPixel applies orientation and strips metadata before upload. Availability depends on the Space and its GPU quota. |
| **This computer** | Install `uv` (on Arch, `sudo pacman -S --needed uv`) and a working NVIDIA CUDA driver. Select **Set up local model** to download the Q8 model (about 4.4 GB) and its Python and CUDA dependencies. Setup tests an upscale on your GPU. Once setup finishes, photos can be processed offline. |

Local mode runs one model tile at a time on the GPU and blends the tiles in system RAM. It has been tested on an 8 GB RTX 4070 Laptop GPU. The local runtime and model are stored under `$XDG_DATA_HOME/claripixel`, which defaults to `~/.local/share/claripixel`. [Kandinsky ImageSR Space](https://huggingface.co/spaces/kandinskylab/Kandinsky-ImageSR-2.0-Demo) · [Local Q8 model](https://huggingface.co/kandinskylab/Kandinsky-ImageSR-2.0-GGUF)

## Enhance a photo

1. **Choose photo…** accepts JPEG, PNG, and WebP files.
2. Choose **2×** or **4×** and set **Creativity** from 0 to 8. Start with 4, or lower it to preserve more of the source detail. Click **Enhance**. When the requested output would exceed 8192 pixels on its longest side, ClariPixel resizes the input first.
3. Switch between **Original** and **Enhanced**. Use **100%** to inspect the details and pan around the image.
4. Choose **Save as… → PNG** for lossless output or **JPEG** for a smaller file at quality 95. You can export both formats from the same result. ClariPixel saves a separate copy.

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Choose a photo |
| Space | Enhance |
| Ctrl+S or Ctrl+Shift+S | Save as PNG or JPEG |
| ? | Show keyboard shortcuts |
| Q | Quit |

## License and credits

ClariPixel is MIT licensed. The desktop integration includes code adapted from the Omarchy app templates and Omacut by David Heinemeier Hansson. Kandinsky Lab provides the ImageSR model and hosted demo. [MIT license](LICENSE) · [Omacut](https://github.com/omacom/omacut) · [Kandinsky ImageSR](https://github.com/kandinskylab/kandinsky-image-sr)
