# Choosing a denoiser

Skit Photo can select [ray traversal](vulkan/README.md) and denoising independently. Its optional Open Image Denoise 2 (OIDN) stage can run on a CPU or a supported GPU. The default stays on CPU for repeatability. The rest of the shading, motion and image processing pipeline remains unchanged.

## Find devices

Run `./skit-photo --devices` on the render machine. This queries the local OIDN runtime. A CPU-only machine might return

```json
{"renderer":"cpu","rayDevices":["cpu"],"default":"cpu","oidn":["cpu"],"fallback":"guided"}
```

The `oidn` list contains one entry per available denoising backend, ordered by OIDN's estimate of speed. An empty list usually means the runtime is missing or has no supported devices. A library with GPU plugins still needs the matching hardware and driver. Discovery does not allocate frame-sized buffers or guarantee a filter will run.

## Render

Use `denoiseDevice` in the **shot JSON** when opening a new process. The shot applies to all frames of a session. Use the usual `denoise` and `cleanup` settings to request denoising.

```json
{
  "feature":true, "camera":"Lens", "time":1.5,
  "width":1280, "height":640, "samples":32,
  "denoise":true, "cleanup":0.93, "denoiseDevice":"auto"
}
```

| Setting | Behavior |
| --- | --- |
| `cpu` or omitted | Use OIDN on the CPU. |
| `auto` | Use the first supported backend in the physical preference order. This may be the CPU. |
| `cuda`, `hip`, `sycl` | Request a specific GPU backend. If unavailable, use the CPU. |

The filter caches its device and uses the same RT filter with HDR, albedo and normal guides on every backend. A GPU gets three linear RGB float inputs and returns one RGB float image. Four device buffers are reused until the byte size changes. They cost 48 bytes per pixel in total, about 54 MiB at 1536 × 768, in addition to OIDN's own working memory. GPU transfer and first-use costs can exceed the benefit on small frames.

If the GPU fails to initialize, allocate, transfer or execute, Skit retries the same inputs on the CPU. If OIDN is unavailable or the CPU path fails, the existing two-pass guided filter takes over. A fallback sticks for the remaining requests in this process. Restart the process to retry a failed backend.

When the shot explicitly selects a backend, look for `denoiseDevice` in the render receipt. This reports the active backend, `guided` after fallback or `off` when denoising is disabled. A multiple-frame receipt reports the final active backend. Request single-frame receipts if a device change would affect your delivery. Omit the setting to keep the existing receipt format.

A GPU can return slightly different values from CPU inference. For a quality check, render the same frame on CPU and the requested backend, confirm both receipts, compare the pictures and measure repeated requests in a warm session. The current CPU-only tests establish no GPU throughput or GPU pixel-parity result.

## Check an installation

From the checkout root with a release build and a C compiler available, run

```sh
blood test -k denoise photo
python3 checks/device.py ./skit-photo
cc -std=c11 -O2 checks/device_buffers.c -ldl -pthread -o .blood/check-device-buffers
.blood/check-device-buffers
```

The last check runs the actual device-buffer copy and filter path on the OIDN CPU backend. It verifies exact agreement with the CPU shared-memory path on repeated inputs and after resizing. Exit 77 indicates the required CPU backend or staging API is unavailable. On a supported GPU machine run `python3 checks/device.py ./skit-photo --require cuda` or replace `cuda` with `hip` or `sycl`. This test fails on fallback from that backend.

See [OIDN's device, buffer and filter API](https://www.openimagedenoise.org/documentation.html) for supported hardware and runtime requirements.
